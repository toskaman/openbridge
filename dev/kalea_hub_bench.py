#!/usr/bin/env python3
"""Non-destructive benchmark & forensics suite for Kalea Informatique USB 3.2 Gen2 7-port hub (VIA Labs VL822)."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import platform
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

PARTNER_NAME = "Kalea Informatique"
PRODUCT_NAME = "Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports (HUB USB 3.2 10G x7 on-off)"
VL822_VID = "2109"
VL822_PID_USB2 = "2822"
VL822_PID_USB3 = "0822"
VL822_PIDS = {VL822_PID_USB2, VL822_PID_USB3}
SAFE_BENCH_DIR = "_ob_kalea_bench"
MIN_FREE_BYTES = 256 * 1024 * 1024

# Known USB serial / UART chips for retention & unique-serial diagnostics
KNOWN_SERIAL_CHIPS: dict[tuple[str, str], dict[str, Any]] = {
    ("303A", "1001"): {"chip": "Espressif ESP32-C3/S3/C6 USB JTAG/Serial", "typical_unique_serial": True},
    ("303A", "0002"): {"chip": "Espressif ESP32-S2 USB CDC", "typical_unique_serial": True},
    ("1A86", "7523"): {"chip": "WCH CH340/CH340K", "typical_unique_serial": False},
    ("1A86", "7522"): {"chip": "WCH CH340K/CH340N", "typical_unique_serial": False},
    ("1A86", "55D4"): {"chip": "WCH CH9102", "typical_unique_serial": True},
    ("1A86", "5523"): {"chip": "WCH CH341", "typical_unique_serial": False},
    ("10C4", "EA60"): {"chip": "Silicon Labs CP210x", "typical_unique_serial": True},
    ("0403", "6001"): {"chip": "FTDI FT232R", "typical_unique_serial": True},
    ("0403", "6015"): {"chip": "FTDI FT231X", "typical_unique_serial": True},
    ("2E8A", "0005"): {"chip": "Raspberry Pi RP2040 MicroPython/CDC", "typical_unique_serial": True},
}

# Known USB devices for non-destructive OpenBridge inter-device correlation (only used when actually present)
KNOWN_USB_DEVICES: dict[tuple[str, str], dict[str, str]] = {
    ("303A", "1001"): {"id": "airgradient-one", "name": "AirGradient ONE", "kind": "sensor"},
    ("1A86", "7522"): {"id": "crowpanel-43", "name": "CrowPanel-43", "kind": "panel"},
    ("0BDA", "9210"): {"id": "ssk-dk204", "name": "SSK DK204 NVMe", "kind": "storage"},
    ("EBA4", "6579"): {"id": "ugreen-cam-4k", "name": "UGREEN Camera 4K", "kind": "camera"},
    ("1B1C", "0A88"): {"id": "corsair-hs80", "name": "CORSAIR HS80", "kind": "audio"},
}

# Redaction patterns (aligned with dev/device_registry.py PUBLIC rules)
_MAC_COLON_RE = re.compile(
    r"\b([0-9a-fA-F]{2}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2}):[0-9a-fA-F]{2}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\b"
)
_MAC_HYPHEN_RE = re.compile(
    r"\b([0-9a-fA-F]{2})-([0-9a-fA-F]{2})-([0-9a-fA-F]{2})-[0-9a-fA-F]{2}-[0-9a-fA-F]{2}-[0-9a-fA-F]{2}\b"
)
_IPV4_192_RE = re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b")
_IPV4_10_RE = re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
_IPV4_172_RE = re.compile(r"\b(172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_VID_PID_RE = re.compile(r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", re.IGNORECASE)
_COM_PORT_RE = re.compile(r"\((COM\d+)\)", re.IGNORECASE)

# Windows USB IOCTL constants
IOCTL_USB_GET_NODE_INFORMATION = 0x00220408
IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION = 0x00220410
IOCTL_USB_GET_HUB_INFORMATION_EX = 0x00220444
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x00220448
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x0022045C

USB_CONNECTION_STATUS_NAMES = {
    0: "NoDeviceConnected",
    1: "DeviceConnected",
    2: "DeviceFailedEnumeration",
    3: "DeviceGeneralFailure",
    4: "DeviceCausedOvercurrent",
    5: "DeviceNotEnoughPower",
    6: "DeviceNotEnoughBandwidth",
    7: "DeviceHubNestedTooDeeply",
    8: "DeviceInLegacyHub",
    9: "DeviceEnumerating",
    10: "DeviceReset",
}


def redact_serial_or_mac(text: str) -> str:
    """Mask MAC addresses, private RFC1918 IPv4 addresses, and emails before public export."""
    if not isinstance(text, str):
        return text
    out = _MAC_COLON_RE.sub(
        lambda m: f"{m.group(1).lower()}:{m.group(2).lower()}:{m.group(3).lower()}:xx:xx:xx",
        text,
    )
    out = _MAC_HYPHEN_RE.sub(
        lambda m: f"{m.group(1).lower()}:{m.group(2).lower()}:{m.group(3).lower()}:xx:xx:xx",
        out,
    )
    out = _IPV4_192_RE.sub("192.168.x.x", out)
    out = _IPV4_10_RE.sub("10.x.x.x", out)
    out = _IPV4_172_RE.sub(r"\1.x.x", out)
    out = _EMAIL_RE.sub("[REDACTED_EMAIL]", out)
    return out


def redact_data(obj: Any) -> Any:
    """Recursively apply redact_serial_or_mac to all string values in a nested structure."""
    if isinstance(obj, str):
        return redact_serial_or_mac(obj)
    if isinstance(obj, list):
        return [redact_data(v) for v in obj]
    if isinstance(obj, tuple):
        return [redact_data(v) for v in obj]
    if isinstance(obj, dict):
        return {redact_serial_or_mac(str(k)): redact_data(v) for k, v in obj.items()}
    return obj


def parse_usb_vid_pid(instance_id: str | None) -> tuple[str | None, str | None]:
    """Extract uppercase (VID, PID) from a Windows PnP InstanceId or hardware ID."""
    if not instance_id:
        return None, None
    m = _VID_PID_RE.search(instance_id)
    if not m:
        return None, None
    return m.group(1).upper(), m.group(2).upper()


def is_vl822_hub_id(instance_id: str | None) -> bool:
    """Return True if the InstanceId belongs to a VIA Labs VL822 hub (2109:2822 or 2109:0822)."""
    vid, pid = parse_usb_vid_pid(instance_id)
    return vid == VL822_VID and pid in VL822_PIDS


def decode_hub_characteristics(w_hub_characteristics: int) -> dict[str, Any]:
    """Decode USB 2.0/3.x wHubCharacteristics bitfield (PPPS vs ganged power switching)."""
    lps = w_hub_characteristics & 0x0003
    if lps == 0:
        power_mode = "ganged"
    elif lps == 1:
        power_mode = "individual_ppps"
    else:
        power_mode = "no_power_switching_or_reserved"

    ocp = (w_hub_characteristics >> 3) & 0x0003
    if ocp == 0:
        overcurrent_mode = "global"
    elif ocp == 1:
        overcurrent_mode = "individual"
    else:
        overcurrent_mode = "none"

    tt_bits = (w_hub_characteristics >> 5) & 0x0003
    tt_think_time_fs_bits = (tt_bits + 1) * 8

    return {
        "raw": f"0x{w_hub_characteristics:04X}",
        "power_switching_mode": power_mode,
        "ppps_supported": lps == 1,
        "compound_device": bool(w_hub_characteristics & 0x0004),
        "overcurrent_protection_mode": overcurrent_mode,
        "tt_think_time_fs_bit_times": tt_think_time_fs_bits,
        "port_indicators_supported": bool(w_hub_characteristics & 0x0080),
    }


def decode_usb_speed(speed_code: int | None, flags_v2: int | None = None) -> str:
    """Decode negotiated USB link speed from USB_DEVICE_SPEED and EX_V2 flags."""
    if flags_v2 is not None:
        if flags_v2 & 0x04:
            return "SSP 10G"
        if flags_v2 & 0x01:
            return "SS 5G"
    speed_map = {
        0: "LS 1.5M",
        1: "FS 12M",
        2: "HS 480M",
        3: "SS 5G",
    }
    if speed_code is None:
        return "UNKNOWN"
    return speed_map.get(speed_code, f"UNKNOWN({speed_code})")


def decode_usb_v2_flags(flags: int, protocols: int = 0) -> dict[str, bool]:
    """Decode USB_NODE_CONNECTION_INFORMATION_EX_V2 flags and protocol bits."""
    return {
        "operating_ss_or_higher": bool(flags & 0x01),
        "ss_capable_or_higher": bool(flags & 0x02),
        "operating_ssp_or_higher": bool(flags & 0x04),
        "ssp_capable_or_higher": bool(flags & 0x08),
        "proto_usb110": bool(protocols & 0x01),
        "proto_usb200": bool(protocols & 0x02),
        "proto_usb300": bool(protocols & 0x04),
    }


def validate_safe_path(path: str, allow_readonly: bool = False) -> str:
    """Reject raw disks, path traversal, and OS directories; enforce isolated bench dir for writes."""
    if not path or not isinstance(path, str):
        raise ValueError("Empty path rejected")
    low = path.strip().lower()
    if low.startswith(("\\\\.\\", "\\\\?\\", "/dev/")):
        raise ValueError(f"Raw device path rejected: {path}")
    raw_p = Path(path)
    if ".." in raw_p.parts:
        raise ValueError(f"Path traversal rejected: {path}")

    resolved = raw_p.resolve()
    res_str = str(resolved).lower()
    forbidden_prefixes = (
        "c:\\windows",
        "c:\\program files",
        "c:\\program files (x86)",
        "c:\\programdata",
        "/etc",
        "/usr",
        "/bin",
        "/sbin",
        "/boot",
        "/sys",
        "/proc",
    )
    for pref in forbidden_prefixes:
        if res_str == pref or res_str.startswith(pref + os.sep) or res_str.startswith(pref + "/"):
            raise ValueError(f"System directory rejected: {path}")

    if not allow_readonly:
        parts_lower = [part.lower() for part in resolved.parts]
        if SAFE_BENCH_DIR.lower() not in parts_lower:
            raise ValueError(f"Write target must reside inside '{SAFE_BENCH_DIR}': {path}")
        if resolved == resolved.anchor or resolved.parent == resolved:
            raise ValueError(f"Root path rejected for write: {path}")
    return str(resolved)


def _norm_id(instance_id: str | None) -> str:
    return (instance_id or "").strip().upper()


def _extract_usb_serial_from_instance_id(instance_id: str | None) -> tuple[str | None, bool]:
    """Extract tail segment of USB InstanceId and indicate whether it looks like a hardware serial."""
    if not instance_id:
        return None, False
    parts = instance_id.split("\\")
    if len(parts) < 3:
        return None, False
    tail = parts[-1].strip()
    if not tail:
        return None, False
    # Windows generates port-based instance IDs containing '&' (e.g. '6&1A2B3C4D&0&3')
    # whenever a USB device lacks a unique iSerialNumber descriptor.
    has_hw_serial = "&" not in tail
    return tail, has_hw_serial


def classify_device_tier(
    instance_id: str,
    parent_map: dict[str, str],
    hub_tiers: dict[str, str],
) -> dict[str, Any]:
    """Walk up parent_map to classify a device as tier-1, tier-2, or outside the Kalea VL822 hub."""
    norm_parents = {_norm_id(k): _norm_id(v) for k, v in parent_map.items() if k}
    norm_hubs = {_norm_id(k): v for k, v in hub_tiers.items() if k}

    cur = _norm_id(instance_id)
    visited: set[str] = set()
    hops = 0
    while cur and cur not in visited:
        visited.add(cur)
        parent = norm_parents.get(cur)
        if not parent:
            break
        hops += 1
        if parent in norm_hubs:
            _, pid = parse_usb_vid_pid(parent)
            bus = "USB3" if pid == VL822_PID_USB3 else ("USB2" if pid == VL822_PID_USB2 else None)
            return {
                "under_kalea_hub": True,
                "tier": norm_hubs[parent],
                "hub_instance_id": parent,
                "hub_bus": bus,
                "hop_depth": hops,
            }
        cur = parent
    return {
        "under_kalea_hub": False,
        "tier": "outside",
        "hub_instance_id": None,
        "hub_bus": None,
        "hop_depth": 0,
    }


_HEALTHY_PNP_STATUSES = frozenset({
    "OK",
    "UNKNOWN",
    "STARTED",
    "DÉBUT",
    "DEBUT",
    "DÉMARRÉ",
    "DEMARRE",
    "RUNNING",
    "ACTIF",
    "ACTIVE",
})
_PORT_NUM_RE = re.compile(r"Port_#0*(\d+)", re.IGNORECASE)


def _instance_id_from_device_path(device_path: str | None) -> str | None:
    """Convert a Win32 SetupAPI USB device interface path into its PnP InstanceId."""
    if not device_path:
        return None
    s = device_path.strip()
    for prefix in ("\\\\?\\", "\\\\.\\"):
        if s.startswith(prefix):
            s = s[len(prefix) :]
            break
    brace_idx = s.find("#{")
    if brace_idx != -1:
        s = s[:brace_idx]
    parts = [p for p in s.split("#") if p]
    if len(parts) < 3:
        return None
    return "\\".join(parts[:3]).upper()


def _extract_port_number_from_hub_node(node: dict[str, Any]) -> int | None:
    """Extract the upstream port number of a hub node from LocationInformation or InstanceId tail."""
    loc = str(node.get("location_info") or "")
    m = _PORT_NUM_RE.search(loc)
    if m:
        return int(m.group(1))
    iid = str(node.get("instance_id") or "")
    parts = iid.split("\\")
    if len(parts) >= 3 and "&" in parts[-1]:
        tail_last = parts[-1].split("&")[-1]
        if tail_last.isdigit():
            return int(tail_last)
    return None


def _parse_pyserial_location_ports(location: str | None) -> tuple[str | None, list[int]]:
    """Parse a pyserial USB location string (e.g. '1-8.3:x.0' or '1-8.4.1') into (bus, [port_chain])."""
    if not location or not isinstance(location, str):
        return None, []
    base = location.strip().split(":", 1)[0]
    if "-" not in base:
        return None, []
    bus, path_part = base.split("-", 1)
    ports: list[int] = []
    for seg in path_part.split("."):
        if not seg.isdigit():
            return None, []
        ports.append(int(seg))
    return bus, ports


def analyze_vl822_topology(
    pnp_devices: list[dict[str, Any]],
    ioctl_hubs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Analyze PnP records and optional Win32 IOCTL data for Kalea VL822 cascade topology and anomalies."""
    ioctl_hubs = ioctl_hubs or []
    parent_map: dict[str, str] = {}
    by_id: dict[str, dict[str, Any]] = {}

    for rec in pnp_devices:
        iid = _norm_id(rec.get("InstanceId") or rec.get("instance_id"))
        if not iid:
            continue
        parent = _norm_id(rec.get("Parent") or rec.get("parent"))
        if parent:
            parent_map[iid] = parent
        by_id[iid] = dict(rec)

    # Enrich VL822 nodes and missing cascade parent links from Win32 IOCTL hubs
    ioctl_hub_refs: list[tuple[str, dict[str, Any]]] = []
    present_by_vid_pid: dict[tuple[str, str], int] = {}
    for iid, rec in by_id.items():
        if is_vl822_hub_id(iid):
            v, p = parse_usb_vid_pid(iid)
            rec_present = bool(rec.get("Present") if "Present" in rec else rec.get("present", False))
            if v and p and rec_present:
                present_by_vid_pid[(v, p)] = present_by_vid_pid.get((v, p), 0) + 1

    ioctl_vid_pid_seen: dict[tuple[str, str], int] = {}
    for idx, hub in enumerate(ioctl_hubs):
        h_vid = str(hub.get("vid") or "").upper()
        h_pid = str(hub.get("pid") or "").upper()
        if h_vid != VL822_VID or h_pid not in VL822_PIDS:
            continue
        derived_iid = _instance_id_from_device_path(hub.get("device_path"))
        if derived_iid:
            if derived_iid not in by_id:
                by_id[derived_iid] = {
                    "InstanceId": derived_iid,
                    "FriendlyName": f"VIA Labs VL822 Hub ({'USB3' if h_pid == VL822_PID_USB3 else 'USB2'})",
                    "Class": "USB",
                    "Status": "OK",
                    "Present": True,
                    "Parent": "",
                    "LocationInformation": "",
                    "Source": "ioctl",
                }
                present_by_vid_pid[(h_vid, h_pid)] = present_by_vid_pid.get((h_vid, h_pid), 0) + 1
            else:
                if "Present" in by_id[derived_iid]:
                    by_id[derived_iid]["Present"] = True
                else:
                    by_id[derived_iid]["present"] = True
            ioctl_hub_refs.append((derived_iid, hub))
        else:
            seen_n = ioctl_vid_pid_seen.get((h_vid, h_pid), 0) + 1
            ioctl_vid_pid_seen[(h_vid, h_pid)] = seen_n
            if seen_n > present_by_vid_pid.get((h_vid, h_pid), 0):
                synth_iid = f"USB\\VID_{h_vid}&PID_{h_pid}\\IOCTL_HUB_{idx}"
                by_id[synth_iid] = {
                    "InstanceId": synth_iid,
                    "FriendlyName": f"VIA Labs VL822 Hub ({'USB3' if h_pid == VL822_PID_USB3 else 'USB2'})",
                    "Class": "USB",
                    "Status": "OK",
                    "Present": True,
                    "Parent": "",
                    "LocationInformation": "",
                    "Source": "ioctl",
                }
                present_by_vid_pid[(h_vid, h_pid)] = present_by_vid_pid.get((h_vid, h_pid), 0) + 1
                ioctl_hub_refs.append((synth_iid, hub))
            else:
                matching_existing = [
                    k for k, rec in sorted(by_id.items())
                    if parse_usb_vid_pid(k) == (h_vid, h_pid)
                    and bool(rec.get("Present") if "Present" in rec else rec.get("present", False))
                    and all(ref_id != k for ref_id, _ in ioctl_hub_refs)
                ]
                if matching_existing:
                    ioctl_hub_refs.append((matching_existing[0], hub))

    # Infer missing parent_map edges when an IOCTL hub reports a connected child VL822 hub on a port
    hubs_with_vl_child: set[str] = set()
    for h_iid, hub in ioctl_hub_refs:
        for port in hub.get("ports") or []:
            if (
                port.get("connected")
                and port.get("is_hub")
                and str(port.get("vid") or "").upper() == VL822_VID
                and str(port.get("pid") or "").upper() in VL822_PIDS
            ):
                hubs_with_vl_child.add(h_iid)

    for h_iid, hub in ioctl_hub_refs:
        for port in hub.get("ports") or []:
            if not (port.get("connected") and port.get("is_hub")):
                continue
            c_vid = str(port.get("vid") or "").upper()
            c_pid = str(port.get("pid") or "").upper()
            if c_vid != VL822_VID or c_pid not in VL822_PIDS:
                continue
            already_linked = any(
                parent_map.get(k) == h_iid and parse_usb_vid_pid(k) == (c_vid, c_pid)
                for k in by_id
            )
            if already_linked:
                continue
            candidates = [
                k for k, rec in sorted(by_id.items())
                if k != h_iid
                and k not in hubs_with_vl_child
                and parse_usb_vid_pid(k) == (c_vid, c_pid)
                and bool(rec.get("Present") if "Present" in rec else rec.get("present", False))
                and not is_vl822_hub_id(parent_map.get(k))
            ]
            if candidates:
                parent_map[candidates[0]] = h_iid

    vl822_nodes: list[dict[str, Any]] = []
    vl822_ids: set[str] = set()
    for iid in by_id:
        if is_vl822_hub_id(iid):
            vl822_ids.add(iid)

    hub_tiers: dict[str, str] = {}
    for iid in sorted(vl822_ids):
        rec = by_id[iid]
        vid, pid = parse_usb_vid_pid(iid)
        # Determine tier depth by counting VL822 ancestors
        vl_ancestors = 0
        cur = parent_map.get(iid)
        visited: set[str] = {iid}
        parent_vl822 = None
        while cur and cur not in visited:
            visited.add(cur)
            if cur in vl822_ids or is_vl822_hub_id(cur):
                vl_ancestors += 1
                if parent_vl822 is None:
                    parent_vl822 = cur
            cur = parent_map.get(cur)
        tier = f"tier-{vl_ancestors + 1}"
        hub_tiers[iid] = tier
        present = bool(rec.get("Present") if "Present" in rec else rec.get("present", False))
        status = str(rec.get("Status") or rec.get("status") or "Unknown")
        vl822_nodes.append({
            "instance_id": iid,
            "vid": vid,
            "pid": pid,
            "bus": "USB3" if pid == VL822_PID_USB3 else "USB2",
            "tier": tier,
            "parent": parent_map.get(iid),
            "parent_vl822": parent_vl822,
            "present": present,
            "status": status,
            "friendly_name": rec.get("FriendlyName") or rec.get("Name") or rec.get("friendly_name") or "",
            "location_info": rec.get("LocationInformation") or rec.get("location_info") or "",
        })

    present_2822 = [n for n in vl822_nodes if n["pid"] == VL822_PID_USB2 and n["present"]]
    present_0822 = [n for n in vl822_nodes if n["pid"] == VL822_PID_USB3 and n["present"]]
    ghost_0822 = [n for n in vl822_nodes if n["pid"] == VL822_PID_USB3 and not n["present"]]

    tier1_present = [n for n in vl822_nodes if n["present"] and n["tier"] == "tier-1"]
    tier2_present = [n for n in vl822_nodes if n["present"] and n["tier"] == "tier-2"]
    cascade_detected = bool(tier1_present and tier2_present)

    anomalies: list[dict[str, Any]] = []
    hs_only_fallback = bool(present_2822) and not bool(present_0822)
    if hs_only_fallback:
        reason = (
            "PID_0822 present=False (ghost/disconnected SuperSpeed hub)"
            if ghost_0822
            else "PID_0822 absent (no SuperSpeed hub enumerated)"
        )
        anomalies.append({
            "code": "VL822_HS_ONLY_FALLBACK",
            "severity": "warning",
            "message": (
                f"{PARTNER_NAME} VL822 USB 2.0 hub (PID_2822) is active while USB 3.x SuperSpeed hub "
                f"(PID_0822) is not present ({reason}). Hub is operating in USB 2.0 High-Speed only fallback."
            ),
        })

    if (present_2822 or present_0822) and not cascade_detected:
        anomalies.append({
            "code": "VL822_INCOMPLETE_CASCADE",
            "severity": "warning",
            "message": (
                f"{PARTNER_NAME} 7-port VL822 hub normally exposes a 2-tier cascade (tier-1 + tier-2); "
                f"found tier-1={len(tier1_present)}, tier-2={len(tier2_present)}."
            ),
        })

    for n in vl822_nodes:
        if n["present"] and n["status"].strip().upper() not in _HEALTHY_PNP_STATUSES:
            anomalies.append({
                "code": "VL822_PNP_STATUS_DEGRADED",
                "severity": "error",
                "instance_id": n["instance_id"],
                "status": n["status"],
                "message": f"VL822 hub node {n['instance_id']} reports PnP status '{n['status']}'.",
            })

    # Determine highest negotiated mode from IOCTL V2 speed flags or PnP presence
    speeds_seen: list[str] = []
    for h in ioctl_hubs:
        for p in h.get("ports", []):
            spd = p.get("negotiated_speed")
            if spd and spd != "UNKNOWN":
                speeds_seen.append(spd)
        h_spd = h.get("hub_speed")
        if h_spd and h_spd != "UNKNOWN":
            speeds_seen.append(h_spd)

    if not present_2822 and not present_0822:
        negotiated_mode = "NOT_DETECTED"
    elif hs_only_fallback:
        negotiated_mode = "HS_ONLY_USB2"
    elif "SSP 10G" in speeds_seen:
        negotiated_mode = "SSP_10G"
    elif "SS 5G" in speeds_seen:
        negotiated_mode = "SS_5G"
    else:
        negotiated_mode = "SS_OR_SSP"

    return {
        "partner": PARTNER_NAME,
        "product": PRODUCT_NAME,
        "chipset": "VIA Labs VL822 (VID_2109: PID_2822 USB2 / PID_0822 USB3)",
        "hub_detected": bool(present_2822 or present_0822),
        "cascade_detected": cascade_detected,
        "hs_only_fallback": hs_only_fallback,
        "negotiated_mode": negotiated_mode,
        "counts": {
            "total_vl822_nodes": len(vl822_nodes),
            "present_pid_2822_usb2": len(present_2822),
            "present_pid_0822_usb3": len(present_0822),
            "ghost_pid_0822_usb3": len(ghost_0822),
            "tier_1_present": len(tier1_present),
            "tier_2_present": len(tier2_present),
        },
        "vl822_nodes": vl822_nodes,
        "hub_tiers": hub_tiers,
        "ioctl_hubs": ioctl_hubs,
        "anomalies": anomalies,
        "parent_map": parent_map,
        "_ioctl_hub_id_map": {h_iid: hub for h_iid, hub in ioctl_hub_refs},
    }


_PNPUTIL_FIELD_MAP: dict[str, str] = {
    # English pnputil /enum-devices fields
    "instance id": "instance_id",
    "device description": "device_description",
    "status": "status",
    "parent": "parent",
    "children": "children",
    "class name": "class_name",
    "class guid": "class_guid",
    "manufacturer name": "manufacturer_name",
    "driver name": "driver_name",
    # French pnputil /enum-devices fields
    "id d'instance": "instance_id",
    "description de l'appareil": "device_description",
    "statut": "status",
    "enfants": "children",
    "nom de la classe": "class_name",
    "guid de classe": "class_guid",
    "nom du fabricant": "manufacturer_name",
    "nom du pilote": "driver_name",
}


_CP1252_ACCENT_BYTES = (
    b"\xe9",
    b"\xe8",
    b"\xe0",
    b"\xea",
    b"\xe7",
    b"\xf4",
    b"\xf9",
    b"\xee",
    b"\xc9",
    b"\xc8",
    b"\xc0",
)
_CP850_ACCENT_BYTES = (b"\x82", b"\x8a", b"\x85", b"\x88", b"\x87", b"\x93", b"\x97", b"\x8c", b"\x90")


def _decode_cmd_output(raw: bytes | str | None) -> str:
    """Decode subprocess bytes safely: strict UTF-8, then CP1252 vs CP850/OEM heuristic fallback."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    if not raw:
        return ""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    cp1252_hits = sum(raw.count(b) for b in _CP1252_ACCENT_BYTES)
    cp850_hits = sum(raw.count(b) for b in _CP850_ACCENT_BYTES)
    if cp850_hits > cp1252_hits:
        encodings = ("cp850", "oem", "cp1252")
    else:
        # Prioritize cp1252 when CP1252 accents (e.g. 0xe9) or NBSP (0xa0) are present
        encodings = ("cp1252", "oem", "cp850")
    for enc in encodings:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("cp1252", errors="replace")


def _run_cmd(cmd: list[str], timeout: int = 30, cwd: Path | None = None) -> tuple[int, str, str]:
    """Run an external command in binary capture mode and decode stdout/stderr safely."""
    try:
        cp = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
        )
        stdout = _decode_cmd_output(cp.stdout) or ""
        stderr = _decode_cmd_output(cp.stderr) or ""
        return cp.returncode, stdout, stderr
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return -1, "", str(exc)


def _normalize_pnputil_key(raw_key: str) -> str:
    """Normalize English/French pnputil field labels (including NBSP or CP850-decoded 0xa0)."""
    key = raw_key.replace("\u2019", "'").replace("\u2018", "'").replace("\u00a0", " ")
    key = re.sub(r"\s+", " ", key).strip().rstrip("á").strip().lower()
    return key


def _pnputil_status_is_present(status: str | None) -> bool:
    """Return True if a French/English pnputil status string indicates a present/active device."""
    s = (status or "").replace("\u00a0", " ").strip().lower()
    if not s:
        return False
    if s in ("déconnecté", "deconnecte", "disconnected", "stopped", "arrêté", "arrete", "unknown", "inconnu"):
        return False
    if s.startswith(("déconnect", "deconnect", "disconnect")):
        return False
    if s in ("début", "debut", "démarré", "demarre", "started", "ok", "running", "actif", "active"):
        return True
    if s.startswith(("début", "debut", "démarr", "demarr", "start")):
        return True
    return False


def parse_pnputil_block(block: str) -> dict[str, Any]:
    """Parse a single English or French pnputil /enum-devices block into normalized fields."""
    entry: dict[str, Any] = {
        "instance_id": "",
        "device_description": "",
        "status": "",
        "present": False,
        "parent": "",
        "children": [],
        "class_name": "",
    }
    if not block:
        return entry
    normalized_block = block.replace("\u00a0", " ")
    current_field: str | None = None
    for raw_line in normalized_block.splitlines():
        if not raw_line.strip():
            continue
        is_indented = raw_line[:1].isspace()
        colon_idx = raw_line.find(":")
        if not is_indented and colon_idx > 0 and "\\" not in raw_line[:colon_idx]:
            raw_key = raw_line[:colon_idx]
            val = raw_line[colon_idx + 1 :].strip()
            mapped = _PNPUTIL_FIELD_MAP.get(_normalize_pnputil_key(raw_key))
            current_field = mapped
            if mapped == "children":
                if val and val.lower() not in ("none", "aucun", "aucune"):
                    entry["children"].append(val)
            elif mapped:
                entry[mapped] = val
        elif current_field == "children":
            cont = raw_line.strip()
            if cont and cont.lower() not in ("none", "aucun", "aucune"):
                entry["children"].append(cont)
    entry["present"] = _pnputil_status_is_present(entry["status"])
    return entry


def _query_windows_pnp_usb_tree() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Query present Windows PnP USB/Ports/Storage/Camera/Audio devices with Parent & LocationInfo."""
    if sys.platform != "win32":
        return [], {"ok": False, "reason": f"non_windows_platform:{sys.platform}"}

    D = chr(36)
    ps = "\n".join([
        f"{D}ErrorActionPreference = 'SilentlyContinue'",
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}devs = @(Get-PnpDevice -PresentOnly -Class USB,Ports,USBDevice,DiskDrive,SCSIAdapter,WPD,Camera,AudioEndpoint -ErrorAction SilentlyContinue)",
        f"{D}out = foreach ({D}d in {D}devs) {{",
        f"  {D}props = @(Get-PnpDeviceProperty -InstanceId {D}d.InstanceId -KeyName 'DEVPKEY_Device_Parent','DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue)",
        f"  {D}p = ({D}props | Where-Object {{ {D}_.KeyName -eq 'DEVPKEY_Device_Parent' }} | Select-Object -First 1).Data",
        f"  {D}loc = ({D}props | Where-Object {{ {D}_.KeyName -eq 'DEVPKEY_Device_LocationInfo' }} | Select-Object -First 1).Data",
        f"  [pscustomobject]@{{",
        f"    InstanceId = {D}d.InstanceId",
        f"    FriendlyName = {D}d.FriendlyName",
        f"    Class = {D}d.Class",
        f"    Status = {D}d.Status",
        f"    Present = [bool]{D}d.Present",
        f"    Parent = {D}p",
        f"    LocationInformation = {D}loc",
        "  }",
        "}",
        f"ConvertTo-Json -InputObject @({D}out) -Depth 3 -Compress",
    ])
    rc, stdout, stderr = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=15)
    stdout = stdout or ""
    stderr = stderr or ""
    meta: dict[str, Any] = {"ok": rc == 0, "rc": rc}
    if rc != 0:
        meta["error"] = (stderr or stdout).strip()[:300]
        return [], meta
    raw = stdout.strip()
    if not raw:
        return [], meta
    try:
        parsed = json.loads(raw)
        rows = parsed if isinstance(parsed, list) else ([parsed] if isinstance(parsed, dict) else [])
        meta["count"] = len(rows)
        return rows, meta
    except json.JSONDecodeError as exc:
        meta["ok"] = False
        meta["error"] = f"json_decode_error: {exc}"
        return [], meta


def _query_pnputil_vl822_summary(include_all: bool = False) -> dict[str, Any]:
    """Supplement PnP enumeration with pnputil /enum-devices output for VID_2109."""
    if sys.platform != "win32":
        return {"ok": False, "reason": f"non_windows_platform:{sys.platform}"}
    rc, out, err = _run_cmd(["pnputil", "/enum-devices", "/relations"], timeout=30)
    if rc != 0:
        rc, out, err = _run_cmd(["pnputil", "/enum-devices", "/class", "USB", "/relations"], timeout=30)
    if rc != 0:
        rc, out, err = _run_cmd(["pnputil", "/enum-devices"], timeout=30)
    out = (out or "").replace("\u00a0", " ")
    err = err or ""
    if rc != 0:
        return {"ok": False, "rc": rc, "error": (err or out).strip()[:240]}
    blocks = re.split(r"\r?\n(?:[ \t]*\r?\n)+", out)
    vl_blocks: list[str] = []
    vl_devices: list[dict[str, Any]] = []
    all_devices: list[dict[str, Any]] = []
    for raw_block in blocks:
        stripped = raw_block.strip()
        if not stripped:
            continue
        parsed = parse_pnputil_block(raw_block.strip("\r\n"))
        if parsed["instance_id"]:
            all_devices.append(parsed)
        if "VID_2109" not in stripped.upper():
            continue
        if parsed["instance_id"] and "VID_2109" not in parsed["instance_id"].upper():
            continue
        vl_blocks.append(stripped)
        vl_devices.append(parsed)
    summary: dict[str, Any] = {
        "ok": True,
        "vl822_block_count": len(vl_blocks),
        "vl822_blocks": vl_blocks[:16],
        "vl822_devices": vl_devices[:16],
    }
    if include_all:
        summary["_all_devices"] = all_devices
    return summary


def _probe_win32_usb_hub_ioctls() -> list[dict[str, Any]]:
    """Query Win32 USB hub descriptors and IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 via ctypes."""
    if sys.platform != "win32":
        return []

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("InterfaceClassGuid", GUID),
            ("Flags", wintypes.DWORD),
            ("Reserved", ctypes.c_size_t),
        ]

    class USB_HUB_DESCRIPTOR(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("bDescriptorLength", ctypes.c_ubyte),
            ("bDescriptorType", ctypes.c_ubyte),
            ("bNumberOfPorts", ctypes.c_ubyte),
            ("wHubCharacteristics", ctypes.c_ushort),
            ("bPowerOnToPowerGood", ctypes.c_ubyte),
            ("bHubControlCurrent", ctypes.c_ubyte),
            ("bRemoveAndPowerMask", ctypes.c_ubyte * 64),
        ]

    class USB_HUB_INFORMATION(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("HubDescriptor", USB_HUB_DESCRIPTOR),
            ("HubIsBusPowered", ctypes.c_ubyte),
        ]

    class USB_NODE_INFORMATION(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("NodeType", ctypes.c_uint32),
            ("HubInformation", USB_HUB_INFORMATION),
        ]

    class USB_30_HUB_DESCRIPTOR(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("bLength", ctypes.c_ubyte),
            ("bDescriptorType", ctypes.c_ubyte),
            ("bNumberOfPorts", ctypes.c_ubyte),
            ("wHubCharacteristics", ctypes.c_ushort),
            ("bPowerOnToPowerGood", ctypes.c_ubyte),
            ("bHubControlCurrent", ctypes.c_ubyte),
            ("bHubHdrDecLat", ctypes.c_ubyte),
            ("wHubDelay", ctypes.c_ushort),
            ("DeviceRemovable", ctypes.c_ushort),
        ]

    class USB_HUB_DESC_UNION(ctypes.Union):
        _pack_ = 1
        _fields_ = [
            ("UsbHubDescriptor", USB_HUB_DESCRIPTOR),
            ("Usb30HubDescriptor", USB_30_HUB_DESCRIPTOR),
        ]

    class USB_HUB_INFORMATION_EX(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("HubType", ctypes.c_uint32),
            ("HighestPortNumber", ctypes.c_ushort),
            ("u", USB_HUB_DESC_UNION),
        ]

    class USB_DEVICE_DESCRIPTOR(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("bLength", ctypes.c_ubyte),
            ("bDescriptorType", ctypes.c_ubyte),
            ("bcdUSB", ctypes.c_ushort),
            ("bDeviceClass", ctypes.c_ubyte),
            ("bDeviceSubClass", ctypes.c_ubyte),
            ("bDeviceProtocol", ctypes.c_ubyte),
            ("bMaxPacketSize0", ctypes.c_ubyte),
            ("idVendor", ctypes.c_ushort),
            ("idProduct", ctypes.c_ushort),
            ("bcdDevice", ctypes.c_ushort),
            ("iManufacturer", ctypes.c_ubyte),
            ("iProduct", ctypes.c_ubyte),
            ("iSerialNumber", ctypes.c_ubyte),
            ("bNumConfigurations", ctypes.c_ubyte),
        ]

    class USB_NODE_CONNECTION_INFORMATION_EX_V2(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("ConnectionIndex", ctypes.c_uint32),
            ("Length", ctypes.c_uint32),
            ("SupportedUsbProtocols", ctypes.c_uint32),
            ("Flags", ctypes.c_uint32),
        ]

    results: list[dict[str, Any]] = []
    try:
        setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except OSError:
        return results

    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    DIGCF_PRESENT = 0x00000002
    DIGCF_DEVICEINTERFACE = 0x00000010
    GENERIC_WRITE = 0x40000000
    GENERIC_READ = 0x80000000
    FILE_SHARE_RW = 0x00000003
    OPEN_EXISTING = 3

    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.DeviceIoControl.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.DeviceIoControl.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = wintypes.BOOL

    # GUID_DEVINTERFACE_USB_HUB = {f18a0e88-c30c-11d0-8815-00a0c906bed8}
    hub_guid = GUID(0xF18A0E88, 0xC30C, 0x11D0, (ctypes.c_ubyte * 8)(0x88, 0x15, 0x00, 0xA0, 0xC9, 0x06, 0xBE, 0xD8))
    hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(hub_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not hdev or hdev == INVALID_HANDLE_VALUE:
        return results

    detail_cbsize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
    try:
        idx = 0
        while True:
            ifdata = SP_DEVICE_INTERFACE_DATA()
            ifdata.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(hub_guid), idx, ctypes.byref(ifdata)):
                break
            idx += 1
            req_size = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(ifdata), None, 0, ctypes.byref(req_size), None)
            if req_size.value <= 4:
                continue
            buf = ctypes.create_string_buffer(req_size.value)
            struct.pack_into("<I", buf, 0, detail_cbsize)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(ifdata), buf, req_size.value, ctypes.byref(req_size), None
            ):
                continue
            dev_path = buf.raw[4:].decode("utf-16-le", errors="ignore").split("\x00", 1)[0]
            vid, pid = parse_usb_vid_pid(dev_path)
            if vid != VL822_VID or pid not in VL822_PIDS:
                continue

            h_hub = kernel32.CreateFileW(dev_path, GENERIC_WRITE, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
            if not h_hub or h_hub == INVALID_HANDLE_VALUE:
                h_hub = kernel32.CreateFileW(dev_path, GENERIC_READ, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
            if not h_hub or h_hub == INVALID_HANDLE_VALUE:
                results.append({"device_path": dev_path, "vid": vid, "pid": pid, "open_error": ctypes.get_last_error()})
                continue

            try:
                hub_entry: dict[str, Any] = {
                    "device_path": dev_path,
                    "vid": vid,
                    "pid": pid,
                    "bus": "USB3" if pid == VL822_PID_USB3 else "USB2",
                    "bNbrPorts": 0,
                    "hub_characteristics": {},
                    "hub_is_bus_powered": None,
                    "ports": [],
                }
                returned = wintypes.DWORD(0)
                node_info = USB_NODE_INFORMATION()
                if kernel32.DeviceIoControl(
                    h_hub, IOCTL_USB_GET_NODE_INFORMATION,
                    ctypes.byref(node_info), ctypes.sizeof(node_info),
                    ctypes.byref(node_info), ctypes.sizeof(node_info),
                    ctypes.byref(returned), None,
                ):
                    desc = node_info.HubInformation.HubDescriptor
                    hub_entry["bNbrPorts"] = int(desc.bNumberOfPorts)
                    hub_entry["hub_characteristics"] = decode_hub_characteristics(int(desc.wHubCharacteristics))
                    hub_entry["hub_is_bus_powered"] = bool(node_info.HubInformation.HubIsBusPowered)
                    hub_entry["power_on_to_power_good_ms"] = int(desc.bPowerOnToPowerGood) * 2
                    hub_entry["hub_control_current_ma"] = int(desc.bHubControlCurrent)

                hub_ex = USB_HUB_INFORMATION_EX()
                if kernel32.DeviceIoControl(
                    h_hub, IOCTL_USB_GET_HUB_INFORMATION_EX,
                    ctypes.byref(hub_ex), ctypes.sizeof(hub_ex),
                    ctypes.byref(hub_ex), ctypes.sizeof(hub_ex),
                    ctypes.byref(returned), None,
                ):
                    hub_type_map = {1: "UsbRootHub", 2: "UsbHub", 3: "Usb30Hub"}
                    hub_entry["hub_type"] = hub_type_map.get(int(hub_ex.HubType), f"Unknown({hub_ex.HubType})")
                    if hub_ex.HighestPortNumber:
                        hub_entry["bNbrPorts"] = int(hub_ex.HighestPortNumber)
                    if hub_ex.HubType == 3:
                        d30 = hub_ex.u.Usb30HubDescriptor
                        hub_entry["hub_characteristics"] = decode_hub_characteristics(int(d30.wHubCharacteristics))
                        hub_entry["power_on_to_power_good_ms"] = int(d30.bPowerOnToPowerGood) * 2
                        hub_entry["hub_delay_ns"] = int(d30.wHubDelay)

                n_ports = min(max(int(hub_entry["bNbrPorts"]), 0), 32)
                for port_num in range(1, n_ports + 1):
                    conn_buf = ctypes.create_string_buffer(1024)
                    struct.pack_into("<I", conn_buf, 0, port_num)
                    if not kernel32.DeviceIoControl(
                        h_hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX,
                        conn_buf, len(conn_buf), conn_buf, len(conn_buf),
                        ctypes.byref(returned), None,
                    ):
                        continue
                    dd = USB_DEVICE_DESCRIPTOR.from_buffer_copy(conn_buf.raw[4:22])
                    cur_cfg, speed_code, is_hub, dev_addr, open_pipes, conn_status = struct.unpack_from(
                        "<BBBHII", conn_buf, 22
                    )
                    v2 = USB_NODE_CONNECTION_INFORMATION_EX_V2()
                    v2.ConnectionIndex = port_num
                    v2.Length = ctypes.sizeof(v2)
                    v2.SupportedUsbProtocols = 0x07
                    v2_ok = bool(kernel32.DeviceIoControl(
                        h_hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2,
                        ctypes.byref(v2), ctypes.sizeof(v2),
                        ctypes.byref(v2), ctypes.sizeof(v2),
                        ctypes.byref(returned), None,
                    ))
                    flags_v2 = int(v2.Flags) if v2_ok else None
                    protos_v2 = int(v2.SupportedUsbProtocols) if v2_ok else 0

                    max_power_ma = None
                    if conn_status == 1:
                        req_buf = ctypes.create_string_buffer(12 + 255)
                        # USB_DESCRIPTOR_REQUEST: ConnectionIndex(4), bmRequest(1), bRequest(1), wValue(2), wIndex(2), wLength(2)
                        struct.pack_into("<IBBHHH", req_buf, 0, port_num, 0x80, 0x06, 0x0200, 0, 9)
                        if kernel32.DeviceIoControl(
                            h_hub, IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION,
                            req_buf, len(req_buf), req_buf, len(req_buf),
                            ctypes.byref(returned), None,
                        ) and returned.value >= 21:
                            b_max_power = req_buf.raw[12 + 8]
                            unit_ma = 8 if dd.bcdUSB >= 0x0300 else 2
                            max_power_ma = int(b_max_power) * unit_ma

                    port_info: dict[str, Any] = {
                        "port": port_num,
                        "connection_status": USB_CONNECTION_STATUS_NAMES.get(conn_status, f"Status({conn_status})"),
                        "connected": conn_status == 1,
                        "is_hub": bool(is_hub),
                        "vid": f"{dd.idVendor:04X}" if conn_status == 1 else None,
                        "pid": f"{dd.idProduct:04X}" if conn_status == 1 else None,
                        "bcdUSB": f"{(dd.bcdUSB >> 8):x}.{(dd.bcdUSB & 0xFF):02x}" if conn_status == 1 else None,
                        "speed_code": int(speed_code),
                        "negotiated_speed": decode_usb_speed(int(speed_code), flags_v2) if conn_status == 1 else "UNCONNECTED",
                        "v2_flags": decode_usb_v2_flags(flags_v2, protos_v2) if flags_v2 is not None else None,
                        "max_power_ma": max_power_ma,
                        "open_pipes": int(open_pipes),
                        "current_config": int(cur_cfg),
                        "device_address": int(dev_addr),
                    }
                    hub_entry["ports"].append(port_info)
                results.append(hub_entry)
            finally:
                kernel32.CloseHandle(h_hub)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return results


def _merge_pnp_and_pnputil_rows(
    pnp_rows: list[dict[str, Any]],
    pnputil_devices: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Merge PowerShell PnP rows with parsed pnputil /relations devices, backfilling nodes and parents."""
    merged: dict[str, dict[str, Any]] = {}
    for rec in pnp_rows or []:
        iid = _norm_id(rec.get("InstanceId") or rec.get("instance_id"))
        if not iid:
            continue
        row = dict(rec)
        row["InstanceId"] = iid
        if "Parent" not in row and rec.get("parent"):
            row["Parent"] = rec.get("parent")
        merged[iid] = row

    pnp_list = pnputil_devices or []
    # Pass 1: merge explicit pnputil device blocks
    for dev in pnp_list:
        iid = _norm_id(dev.get("instance_id"))
        if not iid:
            continue
        parent = _norm_id(dev.get("parent"))
        status = str(dev.get("status") or "").strip()
        present = bool(dev["present"]) if "present" in dev else _pnputil_status_is_present(status)
        desc = str(dev.get("device_description") or "").strip()
        cls = str(dev.get("class_name") or "").strip()
        if iid in merged:
            row = merged[iid]
            if parent and not _norm_id(row.get("Parent")):
                row["Parent"] = parent
            if desc and not row.get("FriendlyName"):
                row["FriendlyName"] = desc
            if cls and not row.get("Class"):
                row["Class"] = cls
            if status and not row.get("Status"):
                row["Status"] = status
            if present and not row.get("Present"):
                row["Present"] = True
        else:
            merged[iid] = {
                "InstanceId": iid,
                "FriendlyName": desc,
                "Class": cls,
                "Status": status or ("OK" if present else "Unknown"),
                "Present": present,
                "Parent": parent,
                "LocationInformation": "",
                "Source": "pnputil",
            }

    # Pass 2: backfill missing parent links and child stubs from pnputil Children / Enfants
    for dev in pnp_list:
        parent_iid = _norm_id(dev.get("instance_id"))
        if not parent_iid:
            continue
        parent_present = bool(dev["present"]) if "present" in dev else _pnputil_status_is_present(dev.get("status"))
        for raw_child in dev.get("children") or []:
            child_iid = _norm_id(raw_child)
            if not child_iid:
                continue
            if child_iid in merged:
                if not _norm_id(merged[child_iid].get("Parent")):
                    merged[child_iid]["Parent"] = parent_iid
            else:
                merged[child_iid] = {
                    "InstanceId": child_iid,
                    "FriendlyName": "",
                    "Class": "USB" if child_iid.startswith("USB\\") else "",
                    "Status": "OK" if parent_present else "Unknown",
                    "Present": parent_present,
                    "Parent": parent_iid,
                    "LocationInformation": "",
                    "Source": "pnputil_child",
                }

    return list(merged.values())


def probe_vl822_topology() -> dict[str, Any]:
    """Probe Windows PnP/pnputil and Win32 USB hub IOCTLs for Kalea Informatique VL822 hub topology."""
    pnp_rows, pnp_meta = _query_windows_pnp_usb_tree()
    pnputil_info = _query_pnputil_vl822_summary(include_all=True)
    pnputil_all_devices = pnputil_info.pop("_all_devices", [])
    merged_pnp_rows = _merge_pnp_and_pnputil_rows(pnp_rows, pnputil_all_devices)
    ioctl_hubs = _probe_win32_usb_hub_ioctls()
    analysis = analyze_vl822_topology(merged_pnp_rows, ioctl_hubs=ioctl_hubs)
    analysis["pnp_query"] = pnp_meta
    analysis["pnputil"] = pnputil_info
    analysis["pnp_rows_count"] = len(merged_pnp_rows)
    analysis["_pnp_rows"] = merged_pnp_rows
    return analysis


def _classify_device_category(rec: dict[str, Any]) -> str:
    pnp_class = str(rec.get("Class") or "").lower()
    name = str(rec.get("FriendlyName") or "").lower()
    iid = str(rec.get("InstanceId") or "").upper()
    if is_vl822_hub_id(iid) or "usb hub" in name or "root hub" in name:
        return "hub"
    if pnp_class == "ports" or _COM_PORT_RE.search(name):
        return "serial"
    if "uasp" in name or "uas" in name:
        return "storage_uas"
    if pnp_class in ("diskdrive", "usbstor") or iid.startswith(("USBSTOR\\", "SCSI\\")):
        return "storage_msc"
    if pnp_class in ("camera", "image") or "camera" in name or "webcam" in name:
        return "camera"
    if pnp_class == "hidclass" or iid.startswith("HID\\"):
        return "hid"
    if pnp_class == "net" or "ethernet" in name or "lan" in name:
        return "network"
    if pnp_class in ("media", "audioendpoint"):
        return "audio"
    return "other"


def _list_serial_ports_dynamic() -> tuple[list[dict[str, Any]], bool]:
    """Enumerate COM ports via pyserial if available, without hardcoding any port names."""
    try:
        from serial.tools import list_ports  # type: ignore[import-not-found]
    except Exception:
        return [], False

    out: list[dict[str, Any]] = []
    for p in list_ports.comports():
        vid_s = f"{p.vid:04X}" if getattr(p, "vid", None) is not None else None
        pid_s = f"{p.pid:04X}" if getattr(p, "pid", None) is not None else None
        out.append({
            "device": p.device,
            "description": p.description or "",
            "hwid": p.hwid or "",
            "vid": vid_s,
            "pid": pid_s,
            "serial_number": getattr(p, "serial_number", None),
            "manufacturer": getattr(p, "manufacturer", None),
            "location": getattr(p, "location", None),
        })
    return out, True


def inventory_downstream_ports(topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dynamically discover and classify all downstream devices attached under the Kalea VL822 hub."""
    topo = topology if topology is not None else probe_vl822_topology()
    pnp_rows: list[dict[str, Any]] = topo.get("_pnp_rows") or []
    parent_map: dict[str, str] = topo.get("parent_map") or {}
    hub_tiers: dict[str, str] = topo.get("hub_tiers") or {}
    vl822_nodes: list[dict[str, Any]] = topo.get("vl822_nodes") or []
    ioctl_hubs: list[dict[str, Any]] = topo.get("ioctl_hubs") or []
    ioctl_hub_id_map: dict[str, dict[str, Any]] = topo.get("_ioctl_hub_id_map") or {}

    pyserial_ports, pyserial_available = _list_serial_ports_dynamic()
    pyserial_by_com = {p["device"].upper(): p for p in pyserial_ports}

    tier1: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []
    all_downstream: list[dict[str, Any]] = []
    com_ports: list[dict[str, Any]] = []
    storage_devices: list[dict[str, Any]] = []
    seen_com_ports: set[str] = set()
    orphan_pnp_by_com: dict[str, dict[str, Any]] = {}
    orphan_pnp_by_vid_pid: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for rec in pnp_rows:
        iid = _norm_id(rec.get("InstanceId"))
        if not iid or is_vl822_hub_id(iid):
            continue
        present = bool(rec.get("Present", False))
        if not present:
            continue
        tier_info = classify_device_tier(iid, parent_map, hub_tiers)
        if not tier_info["under_kalea_hub"]:
            fname_o = str(rec.get("FriendlyName") or "")
            com_m_o = _COM_PORT_RE.search(fname_o)
            if com_m_o:
                orphan_pnp_by_com[com_m_o.group(1).upper()] = rec
            v_o, p_o = parse_usb_vid_pid(iid)
            if v_o and p_o:
                orphan_pnp_by_vid_pid.setdefault((v_o, p_o), []).append(rec)
            continue

        vid, pid = parse_usb_vid_pid(iid)
        if not vid:
            # Inherit VID/PID from parent USB node when child is DiskDrive/HID/Ports
            cur = parent_map.get(iid)
            seen: set[str] = set()
            while cur and cur not in seen:
                seen.add(cur)
                v2, p2 = parse_usb_vid_pid(cur)
                if v2 and not is_vl822_hub_id(cur):
                    vid, pid = v2, p2
                    break
                cur = parent_map.get(cur)

        fname = str(rec.get("FriendlyName") or "")
        cat = _classify_device_category(rec)
        com_match = _COM_PORT_RE.search(fname)
        com_name = com_match.group(1).upper() if com_match else None
        inst_serial, has_hw_serial = _extract_usb_serial_from_instance_id(iid)

        entry: dict[str, Any] = {
            "instance_id": iid,
            "friendly_name": fname,
            "pnp_class": rec.get("Class") or "",
            "status": rec.get("Status") or "",
            "vid": vid,
            "pid": pid,
            "category": cat,
            "tier": tier_info["tier"],
            "hub_instance_id": tier_info["hub_instance_id"],
            "hub_bus": tier_info["hub_bus"],
            "hop_depth": tier_info["hop_depth"],
            "com_port": com_name,
            "has_unique_serial": has_hw_serial,
            "serial_token": inst_serial,
        }

        if com_name:
            ps_info = pyserial_by_com.get(com_name)
            chip_meta = KNOWN_SERIAL_CHIPS.get((vid or "", pid or ""), {})
            if ps_info:
                if ps_info.get("serial_number"):
                    entry["serial_token"] = ps_info["serial_number"]
                    entry["has_unique_serial"] = "&" not in str(ps_info["serial_number"])
                entry["pyserial_hwid"] = ps_info.get("hwid")
                entry["pyserial_location"] = ps_info.get("location")
            entry["chip_family"] = chip_meta.get("chip", "Unknown USB-Serial")
            entry["typical_unique_serial"] = chip_meta.get("typical_unique_serial")
            com_ports.append(entry)
            seen_com_ports.add(com_name)

        if cat in ("storage_uas", "storage_msc"):
            storage_devices.append(entry)

        all_downstream.append(entry)
        if tier_info["tier"] == "tier-1":
            tier1.append(entry)
        elif tier_info["tier"] == "tier-2":
            tier2.append(entry)

    # Collect connected non-hub ports from Win32 IOCTL hubs & hub root/cascade port metadata
    ioctl_hub_pairs: list[tuple[str, dict[str, Any]]] = []
    if ioctl_hub_id_map:
        ioctl_hub_pairs = list(ioctl_hub_id_map.items())
    else:
        for idx, h in enumerate(ioctl_hubs):
            h_vid = str(h.get("vid") or "").upper()
            h_pid = str(h.get("pid") or "").upper()
            if h_vid != VL822_VID or h_pid not in VL822_PIDS:
                continue
            h_iid = _instance_id_from_device_path(h.get("device_path")) or f"USB\\VID_{h_vid}&PID_{h_pid}\\IOCTL_HUB_{idx}"
            ioctl_hub_pairs.append((h_iid, h))

    tier1_root_ports: set[int] = set()
    tier1_default_hub: dict[str, Any] | None = None
    tier2_default_hub: dict[str, Any] | None = None
    for n in vl822_nodes:
        if not n.get("present"):
            continue
        if n.get("tier") == "tier-1":
            if tier1_default_hub is None:
                tier1_default_hub = n
            rp = _extract_port_number_from_hub_node(n)
            if rp is not None:
                tier1_root_ports.add(rp)
        elif n.get("tier") == "tier-2" and tier2_default_hub is None:
            tier2_default_hub = n

    cascade_ports: set[int] = set()
    ioctl_nonhub_ports: list[dict[str, Any]] = []
    for h_iid, hub in ioctl_hub_pairs:
        h_tier = hub_tiers.get(h_iid) or "tier-1"
        h_bus = hub.get("bus") or ("USB3" if str(hub.get("pid") or "").upper() == VL822_PID_USB3 else "USB2")
        for port in hub.get("ports") or []:
            if not port.get("connected"):
                continue
            p_vid = str(port.get("vid") or "").upper() or None
            p_pid = str(port.get("pid") or "").upper() or None
            p_num = int(port.get("port") or 0)
            if port.get("is_hub") and p_vid == VL822_VID and p_pid in VL822_PIDS:
                if h_tier == "tier-1" and p_num > 0:
                    cascade_ports.add(p_num)
                continue
            if not port.get("is_hub") and p_vid and p_pid:
                ioctl_nonhub_ports.append({
                    "hub_instance_id": h_iid,
                    "tier": h_tier,
                    "hub_bus": h_bus,
                    "port": p_num,
                    "vid": p_vid,
                    "pid": p_pid,
                    "negotiated_speed": port.get("negotiated_speed"),
                    "max_power_ma": port.get("max_power_ma"),
                })

    used_ioctl_keys: set[tuple[str, int]] = set()

    def _pick_ioctl_port(
        vid: str | None,
        pid: str | None,
        port_chain: list[int],
        preferred_tier: str | None = None,
    ) -> dict[str, Any] | None:
        if not vid or not pid:
            return None
        cands = [
            ip for ip in ioctl_nonhub_ports
            if ip["vid"] == vid and ip["pid"] == pid and (ip["hub_instance_id"], ip["port"]) not in used_ioctl_keys
        ]
        if not cands:
            return None
        if port_chain:
            leaf_port = port_chain[-1]
            inferred_tier = preferred_tier or ("tier-2" if len(port_chain) >= 3 else ("tier-1" if len(port_chain) == 2 else None))
            for ip in cands:
                if ip["port"] == leaf_port and (not inferred_tier or ip["tier"] == inferred_tier):
                    return ip
            for ip in cands:
                if ip["port"] == leaf_port:
                    return ip
        if preferred_tier:
            for ip in cands:
                if ip["tier"] == preferred_tier:
                    return ip
        return cands[0]

    # Enrich/recover COM ports from pyserial via IOCTL ports and USB location paths
    if vl822_nodes or ioctl_nonhub_ports:
        for ps in pyserial_ports:
            com_name = str(ps.get("device") or "").upper()
            if not com_name or com_name in seen_com_ports:
                continue
            ps_vid = (ps.get("vid") or "").upper() or None
            ps_pid = (ps.get("pid") or "").upper() or None
            ps_serial = ps.get("serial_number")
            ps_loc = ps.get("location")
            _, port_chain = _parse_pyserial_location_ports(ps_loc)

            # Skip ports explicitly located on a different root hub port when tier-1 root port is known
            if port_chain and tier1_root_ports and port_chain[0] not in tier1_root_ports:
                continue

            # 1) Try enriching an existing downstream entry (e.g. from pnputil Children) lacking com_port
            matched_existing: dict[str, Any] | None = None
            if ps_vid and ps_pid:
                if ps_serial:
                    for e in all_downstream:
                        if (
                            not e.get("com_port")
                            and e.get("vid") == ps_vid
                            and e.get("pid") == ps_pid
                            and str(e.get("serial_token") or "").upper() == str(ps_serial).upper()
                        ):
                            matched_existing = e
                            break
                if matched_existing is None:
                    for e in all_downstream:
                        if not e.get("com_port") and e.get("vid") == ps_vid and e.get("pid") == ps_pid:
                            matched_existing = e
                            break

            if matched_existing is not None:
                chip_meta = KNOWN_SERIAL_CHIPS.get((ps_vid or "", ps_pid or ""), {})
                matched_existing["com_port"] = com_name
                matched_existing["category"] = "serial"
                if not matched_existing.get("friendly_name"):
                    matched_existing["friendly_name"] = ps.get("description") or f"USB Serial ({com_name})"
                if ps_serial:
                    matched_existing["serial_token"] = ps_serial
                    matched_existing["has_unique_serial"] = "&" not in str(ps_serial)
                matched_existing["pyserial_hwid"] = ps.get("hwid")
                matched_existing["pyserial_location"] = ps_loc
                matched_existing["chip_family"] = chip_meta.get("chip", "Unknown USB-Serial")
                matched_existing["typical_unique_serial"] = chip_meta.get("typical_unique_serial")
                ip = _pick_ioctl_port(ps_vid, ps_pid, port_chain, preferred_tier=matched_existing.get("tier"))
                if ip:
                    used_ioctl_keys.add((ip["hub_instance_id"], ip["port"]))
                    matched_existing["hub_port"] = ip["port"]
                    matched_existing["negotiated_speed"] = ip.get("negotiated_speed")
                    matched_existing["max_power_ma"] = ip.get("max_power_ma")
                com_ports.append(matched_existing)
                seen_com_ports.add(com_name)
                continue

            # 2) Otherwise recover directly from IOCTL port match or pyserial location under tier-1 hub
            ip = _pick_ioctl_port(ps_vid, ps_pid, port_chain)
            matched_tier: str | None = None
            matched_hub_id: str | None = None
            matched_bus: str | None = None
            matched_port_num: int | None = None
            matched_speed: str | None = None
            matched_power: int | None = None

            if ip is not None:
                used_ioctl_keys.add((ip["hub_instance_id"], ip["port"]))
                matched_tier = ip["tier"]
                matched_hub_id = ip["hub_instance_id"]
                matched_bus = ip["hub_bus"]
                matched_port_num = ip["port"]
                matched_speed = ip.get("negotiated_speed")
                matched_power = ip.get("max_power_ma")
            elif port_chain and tier1_root_ports and len(port_chain) >= 2 and port_chain[0] in tier1_root_ports:
                if len(port_chain) >= 3 and (not cascade_ports or port_chain[1] in cascade_ports) and tier2_default_hub:
                    matched_tier = "tier-2"
                    matched_hub_id = tier2_default_hub["instance_id"]
                    matched_bus = tier2_default_hub["bus"]
                elif tier1_default_hub:
                    matched_tier = "tier-1"
                    matched_hub_id = tier1_default_hub["instance_id"]
                    matched_bus = tier1_default_hub["bus"]
                matched_port_num = port_chain[-1]

            if matched_tier is None:
                continue

            orphan_rec = orphan_pnp_by_com.get(com_name)
            if orphan_rec:
                iid = _norm_id(orphan_rec.get("InstanceId"))
                fname = str(orphan_rec.get("FriendlyName") or ps.get("description") or f"USB Serial ({com_name})")
                pnp_cls = str(orphan_rec.get("Class") or "Ports")
                status = str(orphan_rec.get("Status") or "OK")
            else:
                tail = str(ps_serial) if ps_serial else (f"LOC_{ps_loc}" if ps_loc else f"PORT_{matched_port_num or com_name}")
                iid = f"USB\\VID_{ps_vid or '0000'}&PID_{ps_pid or '0000'}\\{tail}".upper()
                fname = str(ps.get("description") or f"USB Serial ({com_name})")
                pnp_cls = "Ports"
                status = "OK"

            chip_meta = KNOWN_SERIAL_CHIPS.get((ps_vid or "", ps_pid or ""), {})
            serial_tok = str(ps_serial) if ps_serial else None
            has_hw_serial = bool(serial_tok and "&" not in serial_tok)
            entry = {
                "instance_id": iid,
                "friendly_name": fname,
                "pnp_class": pnp_cls,
                "status": status,
                "vid": ps_vid,
                "pid": ps_pid,
                "category": "serial",
                "tier": matched_tier,
                "hub_instance_id": matched_hub_id,
                "hub_bus": matched_bus,
                "hop_depth": 1,
                "com_port": com_name,
                "has_unique_serial": has_hw_serial,
                "serial_token": serial_tok,
                "pyserial_hwid": ps.get("hwid"),
                "pyserial_location": ps_loc,
                "chip_family": chip_meta.get("chip", "Unknown USB-Serial"),
                "typical_unique_serial": chip_meta.get("typical_unique_serial"),
                "hub_port": matched_port_num,
                "negotiated_speed": matched_speed,
                "max_power_ma": matched_power,
                "source": "ioctl_pyserial",
            }
            com_ports.append(entry)
            seen_com_ports.add(com_name)
            all_downstream.append(entry)
            if matched_tier == "tier-1":
                tier1.append(entry)
            elif matched_tier == "tier-2":
                tier2.append(entry)

    # Finally, backfill any remaining connected non-hub IOCTL devices not yet represented in all_downstream
    covered_counts: dict[tuple[str, str], int] = {}
    for e in all_downstream:
        if e.get("vid") and e.get("pid"):
            key = (str(e["vid"]).upper(), str(e["pid"]).upper())
            covered_counts[key] = covered_counts.get(key, 0) + 1

    ioctl_seen_counts: dict[tuple[str, str], int] = {}
    for ip in ioctl_nonhub_ports:
        vp_key = (ip["vid"], ip["pid"])
        ioctl_seen_counts[vp_key] = ioctl_seen_counts.get(vp_key, 0) + 1
        if (ip["hub_instance_id"], ip["port"]) in used_ioctl_keys:
            continue
        if ioctl_seen_counts[vp_key] <= covered_counts.get(vp_key, 0):
            continue
        orphan_list = orphan_pnp_by_vid_pid.get(vp_key) or []
        orphan_rec = orphan_list.pop(0) if orphan_list else None
        chip_meta = KNOWN_SERIAL_CHIPS.get(vp_key, {})
        if orphan_rec:
            iid = _norm_id(orphan_rec.get("InstanceId"))
            fname = str(orphan_rec.get("FriendlyName") or chip_meta.get("chip") or f"USB Device {ip['vid']}:{ip['pid']}")
            pnp_cls = str(orphan_rec.get("Class") or "USB")
            status = str(orphan_rec.get("Status") or "OK")
            cat = _classify_device_category(orphan_rec)
            inst_serial, has_hw_serial = _extract_usb_serial_from_instance_id(iid)
        else:
            iid = f"USB\\VID_{ip['vid']}&PID_{ip['pid']}\\HUB_PORT_{ip['port']}"
            fname = chip_meta.get("chip") or f"USB Device {ip['vid']}:{ip['pid']} (Port {ip['port']})"
            pnp_cls = "USB"
            status = "OK"
            cat = "serial" if vp_key in KNOWN_SERIAL_CHIPS else "other"
            inst_serial, has_hw_serial = None, False

        entry = {
            "instance_id": iid,
            "friendly_name": fname,
            "pnp_class": pnp_cls,
            "status": status,
            "vid": ip["vid"],
            "pid": ip["pid"],
            "category": cat,
            "tier": ip["tier"],
            "hub_instance_id": ip["hub_instance_id"],
            "hub_bus": ip["hub_bus"],
            "hop_depth": 1,
            "com_port": None,
            "has_unique_serial": has_hw_serial,
            "serial_token": inst_serial,
            "hub_port": ip["port"],
            "negotiated_speed": ip.get("negotiated_speed"),
            "max_power_ma": ip.get("max_power_ma"),
            "source": "ioctl_port",
        }
        all_downstream.append(entry)
        covered_counts[vp_key] = covered_counts.get(vp_key, 0) + 1
        if cat in ("storage_uas", "storage_msc"):
            storage_devices.append(entry)
        if ip["tier"] == "tier-1":
            tier1.append(entry)
        elif ip["tier"] == "tier-2":
            tier2.append(entry)

    return {
        "partner": PARTNER_NAME,
        "pyserial_available": pyserial_available,
        "total_downstream": len(all_downstream),
        "tier_1_count": len(tier1),
        "tier_2_count": len(tier2),
        "tier_1": tier1,
        "tier_2": tier2,
        "com_ports": com_ports,
        "storage_devices": storage_devices,
        "all_downstream": all_downstream,
    }


def bench_serial_retention(
    duration_s: float = 5.0,
    ports: list[dict[str, Any]] | None = None,
    baudrate: int = 115200,
    allow_reset: bool = False,
) -> dict[str, Any]:
    """Non-destructively probe COM ports under the Kalea hub with dtr=False, rts=False."""
    if ports is None:
        inv = inventory_downstream_ports()
        ports = inv.get("com_ports", [])

    if not ports:
        return {
            "partner": PARTNER_NAME,
            "ports_tested": 0,
            "results": [],
            "note": "No COM ports detected under the Kalea Informatique VL822 hub.",
        }

    try:
        import serial  # type: ignore[import-not-found]
        pyserial_ok = True
    except Exception:
        serial = None
        pyserial_ok = False

    before_names = {p["com_port"] for p in ports if p.get("com_port")}
    results: list[dict[str, Any]] = []

    for p in ports:
        com_name = p.get("com_port")
        if not com_name:
            continue
        rec: dict[str, Any] = {
            "com_port": com_name,
            "vid": p.get("vid"),
            "pid": p.get("pid"),
            "tier": p.get("tier"),
            "hub_bus": p.get("hub_bus"),
            "chip_family": p.get("chip_family", "Unknown USB-Serial"),
            "has_unique_serial": p.get("has_unique_serial"),
            "baudrate": baudrate,
            "non_destructive_no_reset": not allow_reset,
            "open_ok": False,
            "open_latency_ms": None,
            "bytes_read": 0,
            "banner_excerpt": "",
            "read_errors": 0,
            "error": None,
        }
        if not pyserial_ok or serial is None:
            rec["error"] = "pyserial not installed; passive PnP presence only"
            results.append(rec)
            continue

        ser = None
        try:
            ser = serial.Serial()
            ser.port = com_name
            ser.baudrate = baudrate
            ser.timeout = 0.25
            ser.write_timeout = 0.5
            if not allow_reset:
                # Set DTR/RTS low BEFORE opening so ESP32-C3/S3/Heltec boards do not reset.
                ser.dtr = False
                ser.rts = False
            t0 = time.perf_counter()
            ser.open()
            rec["open_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
            rec["open_ok"] = True

            chunks: list[bytes] = []
            deadline = time.monotonic() + max(0.2, duration_s)
            while time.monotonic() < deadline:
                try:
                    data = ser.read(256)
                    if data:
                        chunks.append(data)
                except Exception as exc:
                    rec["read_errors"] += 1
                    rec["error"] = str(exc)
                    break
            raw = b"".join(chunks)
            rec["bytes_read"] = len(raw)
            rec["banner_excerpt"] = raw[:240].decode("utf-8", errors="replace").strip()
        except Exception as exc:
            rec["error"] = str(exc)
            rec["read_errors"] += 1
        finally:
            if ser is not None:
                try:
                    if ser.is_open:
                        ser.close()
                except Exception:
                    pass
        results.append(rec)

    after_ports, _ = _list_serial_ports_dynamic()
    after_names = {p["device"].upper() for p in after_ports} if after_ports else set()
    retained = sorted(before_names & after_names) if after_names else sorted(before_names)
    missing_after = sorted(before_names - after_names) if after_names else []

    return {
        "partner": PARTNER_NAME,
        "pyserial_available": pyserial_ok,
        "duration_s": duration_s,
        "ports_tested": len(results),
        "com_retention": {
            "before": sorted(before_names),
            "retained": retained,
            "missing_after": missing_after,
            "retention_ok": len(missing_after) == 0,
        },
        "results": results,
    }


def _probe_openbridge_local_ports(ports: tuple[int, ...] = (9876, 8765, 8000)) -> list[dict[str, Any]]:
    """Non-destructively test whether local OpenBridge agent/gateway TCP listeners are active."""
    found: list[dict[str, Any]] = []
    for port in ports:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.2)
        try:
            rc = sock.connect_ex(("127.0.0.1", port))
            found.append({"host": "127.0.0.1", "port": port, "listening": rc == 0})
        except OSError as exc:
            found.append({"host": "127.0.0.1", "port": port, "listening": False, "error": str(exc)})
        finally:
            sock.close()
    return found


def bench_openbridge_live_through_hub(run_discover: bool = True, timeout_s: float = 30.0) -> dict[str, Any]:
    """Run real OpenBridge CLI checks (doctor, devices list/discover) and probe active gateway listeners."""
    commands: list[tuple[str, list[str]]] = [
        ("doctor", [sys.executable, "-m", "src.cli", "doctor"]),
        ("devices_list", [sys.executable, "-m", "src.cli", "--json", "devices", "list"]),
    ]
    if run_discover:
        commands.append(("devices_discover", [sys.executable, "-m", "src.cli", "--json", "devices", "discover"]))

    checks: dict[str, Any] = {}
    for label, cmd in commands:
        t0 = time.perf_counter()
        rc, out, err = _run_cmd(cmd, timeout=int(timeout_s), cwd=_ROOT)
        out = out or ""
        err = err or ""
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        parsed_json = None
        if "--json" in cmd and out.strip():
            try:
                parsed_json = json.loads(out)
            except json.JSONDecodeError:
                parsed_json = None
        checks[label] = {
            "cmd": " ".join(cmd),
            "rc": rc,
            "ok": rc == 0,
            "elapsed_ms": dt_ms,
            "json": parsed_json,
            "stdout_excerpt": out.strip()[:1200] if parsed_json is None else None,
            "stderr_excerpt": err.strip()[:400] if err.strip() else None,
        }

    listeners = _probe_openbridge_local_ports()
    active_listeners = [x for x in listeners if x.get("listening")]
    return {
        "partner": PARTNER_NAME,
        "repo_root": str(_ROOT),
        "discover_executed": run_discover,
        "checks": checks,
        "local_gateway_probe": {
            "probed": listeners,
            "active_count": len(active_listeners),
        },
    }


_SENSITIVE_KEY_RE = re.compile(r"(token|secret|password|passwd|api[_-]?key|auth|psk|wifi[_-]?pass)", re.IGNORECASE)
_MAC_KEY_RE = re.compile(r"(serialno|serial[_-]?num|serial|mac|bssid|chip[_-]?id)", re.IGNORECASE)
_HEX12_RE = re.compile(r"\A[0-9a-fA-F]{12}\Z")
_LINE_SECRET_RE = re.compile(
    r'(["\']?(?:token|secret|password|passwd|api[_-]?key|psk|auth)["\']?\s*[:=]\s*["\']?)([^"\'\s,};]+)',
    re.IGNORECASE,
)
_LINE_SERIAL12_RE = re.compile(
    r'(["\']?(?:serialno|serial[_-]?num(?:ber)?|mac|bssid)["\']?\s*[:=]\s*["\']?)([0-9a-fA-F]{6})([0-9a-fA-F]{6})\b',
    re.IGNORECASE,
)


def _redact_telemetry_line(line: str) -> str:
    """Redact MACs, 12-hex serial numbers, RFC1918 IPs, emails, and tokens in serial telemetry text."""
    out = redact_serial_or_mac(line)
    out = _LINE_SECRET_RE.sub(r"\1[REDACTED]", out)
    out = _LINE_SERIAL12_RE.sub(lambda m: f"{m.group(1)}{m.group(2).lower()}xxxxxx", out)
    return out


def _redact_telemetry_obj(obj: Any) -> Any:
    """Recursively redact sensitive keys, MAC/serial hex strings, IPs, and tokens in parsed JSON."""
    if isinstance(obj, str):
        return _redact_telemetry_line(obj)
    if isinstance(obj, list):
        return [_redact_telemetry_obj(v) for v in obj]
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            ks = str(k)
            if _SENSITIVE_KEY_RE.search(ks):
                cleaned[ks] = "[REDACTED]"
            elif _MAC_KEY_RE.search(ks) and isinstance(v, str) and _HEX12_RE.match(v.strip()):
                s = v.strip().lower()
                cleaned[ks] = f"{s[:6]}xxxxxx"
            else:
                cleaned[ks] = _redact_telemetry_obj(v)
        return cleaned
    return obj


def _extract_json_objects_from_line(line: str) -> list[dict[str, Any]]:
    """Extract one or more JSON dicts from a serial log line (standalone or prefixed)."""
    out: list[dict[str, Any]] = []
    decoder = json.JSONDecoder()
    idx = 0
    n = len(line)
    while idx < n:
        brace = line.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(line, brace)
        except json.JSONDecodeError:
            idx = brace + 1
            continue
        if isinstance(obj, dict):
            out.append(obj)
        idx = max(end, brace + 1)
    return out


def _open_serial_port(
    com_port: str,
    baudrate: int = 115200,
    timeout: float = 0.05,
    write_timeout: float = 1.0,
    no_reset: bool = True,
) -> Any:
    """Open a pyserial COM port safely (DTR/RTS low before open when no_reset=True)."""
    import serial  # type: ignore[import-not-found]

    ser = serial.Serial()
    ser.port = com_port
    ser.baudrate = baudrate
    ser.timeout = timeout
    ser.write_timeout = write_timeout
    if no_reset:
        ser.dtr = False
        ser.rts = False
    ser.open()
    return ser


def _read_serial_chunk_fast(ser: Any, max_bytes: int = 1024) -> bytes:
    """Read all queued bytes immediately, or wait for 1 byte up to ser.timeout without stalling."""
    avail = getattr(ser, "in_waiting", 0)
    if isinstance(avail, int) and avail > 0:
        return ser.read(min(avail, max_bytes))
    return ser.read(1)


def _compute_latency_stats(samples_ms: list[float]) -> dict[str, Any]:
    """Compute min, p50, p95, and max latency metrics in milliseconds."""
    if not samples_ms:
        return {"n": 0, "min_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None, "samples_ms": []}
    ordered = sorted(samples_ms)
    n = len(ordered)
    p50_idx = min(n - 1, max(0, int(math.ceil(0.50 * n)) - 1))
    p95_idx = min(n - 1, max(0, int(math.ceil(0.95 * n)) - 1))
    return {
        "n": n,
        "min_ms": round(ordered[0], 2),
        "p50_ms": round(ordered[p50_idx], 2),
        "p95_ms": round(ordered[p95_idx], 2),
        "max_ms": round(ordered[-1], 2),
        "samples_ms": [round(x, 2) for x in samples_ms],
    }


def _discover_crowpanel_psks(explicit_psk: str | None = None) -> tuple[list[tuple[str, str]], list[str]]:
    """Discover candidate OpenBridge PSKs from args, environment, or Vault without exposing secret values."""
    candidates: list[tuple[str, str]] = []
    notes: list[str] = []
    seen: set[str] = set()

    def _add(source: str, val: str | None) -> None:
        if not val or not isinstance(val, str):
            return
        cleaned = val.strip()
        if not cleaned:
            return
        if len(cleaned) < 16:
            notes.append(f"{source}:psk_too_short")
            return
        if cleaned not in seen:
            seen.add(cleaned)
            candidates.append((source, cleaned))

    if explicit_psk:
        _add("explicit", explicit_psk)

    for env_key in ("OPENBRIDGE_CROWPANEL_PSK", "OPENBRIDGE_WINDOWS_PSK"):
        _add(f"env:{env_key}", os.environ.get(env_key))

    try:
        from src.fabric.credential_vault import Vault  # type: ignore[import-not-found]

        vault = Vault()
        for key in ("crowpanel-psk", "windows-bridge-psk", "crowpanel_psk", "windows_bridge_psk"):
            try:
                _add(f"vault:{key}", vault.get(key))
            except Exception as exc:
                notes.append(f"vault:{key}:{type(exc).__name__}")
    except Exception as exc:
        notes.append(f"vault_unavailable:{type(exc).__name__}")

    return candidates, notes


def _parse_v5_selftest(ob_diag_lines: list[str]) -> dict[str, Any] | None:
    """Parse OB-DIAG v5 selftest diagnostic line if captured from serial boot logs."""
    for line in ob_diag_lines:
        low = line.lower()
        if "v5" in low and "selftest" in low:
            passed: bool | None = None
            if any(tok in low for tok in ("fail", "error", "mismatch")):
                passed = False
            elif any(tok in low for tok in ("ok", "pass", "true")):
                passed = True
            return {"line": _redact_telemetry_line(line)[:240], "passed": passed}
    return None


def _is_auth_error_text(err: str | None) -> bool:
    if not err:
        return False
    low = err.lower()
    return any(
        tok in low
        for tok in (
            "failed authentication",
            "auth",
            "sealed handshake failed",
            "sealed channel required",
            "pre-shared key",
            "bridgeautherror",
        )
    )


class _SerialTcpLoopbackBridge:
    """In-memory serial <-> local loopback TCP bridge speaking OpenBridge OB-SER-SYNC framing."""

    SYNC_MARKER = b"OB-SER-SYNC"

    def __init__(self, ser: Any, target_port: int | None = None) -> None:
        self.ser = ser
        self.target_port = target_port
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.pump_error: str | None = None

    def wait_for_sync_and_hello(
        self,
        passive_wait_s: float = 2.5,
        reset_wait_s: float = 8.0,
        allow_reset: bool = True,
    ) -> dict[str, Any]:
        """Read serial stream until OB-SER-SYNC (triggering clean RTS reset if needed) and peek agent.hello."""
        try:
            self.ser.reset_input_buffer()
        except Exception:
            pass

        raw_buf = bytearray()
        sync_idx = -1
        reset_triggered = False

        passive_deadline = time.monotonic() + max(0.2, passive_wait_s)
        while time.monotonic() < passive_deadline:
            chunk = _read_serial_chunk_fast(self.ser, 1024)
            if chunk:
                raw_buf.extend(chunk)
                sync_idx = raw_buf.find(self.SYNC_MARKER)
                if sync_idx != -1:
                    break

        if sync_idx == -1 and allow_reset:
            try:
                self.ser.dtr = False
                self.ser.rts = True
                time.sleep(0.12)
                self.ser.rts = False
                reset_triggered = True
            except Exception:
                reset_triggered = False
            reset_deadline = time.monotonic() + max(1.0, reset_wait_s)
            while time.monotonic() < reset_deadline:
                chunk = _read_serial_chunk_fast(self.ser, 1024)
                if chunk:
                    raw_buf.extend(chunk)
                    sync_idx = raw_buf.find(self.SYNC_MARKER)
                    if sync_idx != -1:
                        break

        pre_bytes = bytes(raw_buf[:sync_idx]) if sync_idx != -1 else bytes(raw_buf)
        pre_text = pre_bytes.decode("utf-8", errors="replace")
        ob_diag_lines = [
            _redact_telemetry_line(ln.strip())
            for ln in pre_text.splitlines()
            if "OB-DIAG" in ln.upper()
        ]
        v5_selftest = _parse_v5_selftest(ob_diag_lines)

        capture: dict[str, Any] = {
            "ob_ser_sync_seen": sync_idx != -1,
            "reset_triggered": reset_triggered,
            "ob_diag_lines": ob_diag_lines[:16],
            "v5_selftest": v5_selftest,
            "agent_hello": None,
            "pre_sync_excerpt": _redact_telemetry_line(pre_text.strip())[:600],
            "_initial_frame_bytes": b"",
        }
        if sync_idx == -1:
            return capture

        rem = bytes(raw_buf[sync_idx + len(self.SYNC_MARKER) :])
        frame_deadline = time.monotonic() + 3.0
        while time.monotonic() < frame_deadline:
            rem = rem.lstrip(b"\r\n")
            if len(rem) >= 4:
                break
            chunk = _read_serial_chunk_fast(self.ser, 512)
            if chunk:
                rem += chunk

        if len(rem) >= 4:
            (frame_len,) = struct.unpack("!I", rem[:4])
            if 1 <= frame_len <= 65536:
                while len(rem) < 4 + frame_len and time.monotonic() < frame_deadline:
                    chunk = _read_serial_chunk_fast(self.ser, max(64, 4 + frame_len - len(rem)))
                    if chunk:
                        rem += chunk
                if len(rem) >= 4 + frame_len:
                    try:
                        parsed = json.loads(rem[4 : 4 + frame_len].decode("utf-8", errors="strict"))
                        if isinstance(parsed, dict):
                            capture["agent_hello"] = _redact_telemetry_obj(parsed)
                    except (ValueError, UnicodeDecodeError):
                        pass

        capture["_initial_frame_bytes"] = rem
        return capture

    def start_pump(self, target_port: int, initial_bytes: bytes = b"") -> None:
        """Connect to local CrowPanel TCP listener, send initial bytes, and pump bidirectionally."""
        self.target_port = target_port
        sock = socket.create_connection(("127.0.0.1", target_port), timeout=5.0)
        sock.settimeout(None)
        if initial_bytes:
            sock.sendall(initial_bytes)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._pump_loop, name="kalea-ob-ser-tcp", daemon=True)
        self._thread.start()

    def _pump_loop(self) -> None:
        sock = self._sock
        if sock is None:
            return
        while not self._stop.is_set():
            did_serial = False
            try:
                avail = getattr(self.ser, "in_waiting", 0)
                if isinstance(avail, int) and avail > 0:
                    sdata = self.ser.read(min(avail, 4096))
                    if sdata:
                        sock.sendall(sdata)
                        did_serial = True
            except Exception as exc:
                self.pump_error = f"serial_rx:{type(exc).__name__}: {exc}"
                break

            try:
                rlist, _, _ = select.select([sock], [], [], 0.0 if did_serial else 0.002)
            except (OSError, ValueError):
                break
            if rlist:
                try:
                    chunk = sock.recv(4096)
                except OSError as exc:
                    self.pump_error = f"tcp_rx:{type(exc).__name__}: {exc}"
                    break
                if not chunk:
                    break
                try:
                    self.ser.write(chunk)
                    self.ser.flush()
                except Exception as exc:
                    self.pump_error = f"serial_tx:{type(exc).__name__}: {exc}"
                    break

    def close(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
            self._thread = None


def _find_com_port_by_vid_pid(
    inventory: dict[str, Any],
    vid: str,
    pids: tuple[str, ...],
) -> dict[str, Any] | None:
    """Find a downstream COM port entry under the Kalea hub matching VID and preferred PID order."""
    com_ports = inventory.get("com_ports") or []
    vid_u = vid.upper()
    for target_pid in pids:
        pid_u = target_pid.upper()
        for entry in com_ports:
            if (
                str(entry.get("vid") or "").upper() == vid_u
                and str(entry.get("pid") or "").upper() == pid_u
                and entry.get("com_port")
            ):
                return entry
    return None


def bench_crowpanel_v5_through_hub(
    inventory: dict[str, Any] | None = None,
    com_port: str | None = None,
    psk: str | None = None,
    baudrate: int = 115200,
    ping_count: int = 10,
    passive_wait_s: float = 2.5,
    reset_wait_s: float = 8.0,
    handshake_timeout_s: float = 8.0,
    allow_reset: bool = True,
    post_connect_fn: Callable[[Any, dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Run live OpenBridge v5 sealed E2E test on CrowPanel-43 (1A86:7522) through the Kalea USB hub."""
    inv = inventory if inventory is not None else inventory_downstream_ports()
    port_entry = _find_com_port_by_vid_pid(inv, "1A86", ("7522", "7523"))
    target_com = com_port or (port_entry.get("com_port") if port_entry else None)

    result: dict[str, Any] = {
        "partner": PARTNER_NAME,
        "device": "CROWPANEL-43",
        "com_port": target_com,
        "vid": (port_entry.get("vid") if port_entry else "1A86") if target_com else None,
        "pid": (port_entry.get("pid") if port_entry else "7522") if target_com else None,
        "tier": port_entry.get("tier") if port_entry else None,
        "hub_bus": port_entry.get("hub_bus") if port_entry else None,
        "pyserial_location": port_entry.get("pyserial_location") if port_entry else None,
        "require_sealed": True,
        "ok": False,
        "auth_blocked": False,
        "skipped": False,
        "psk_source": None,
        "handshake": None,
        "ping": None,
        "panel_info": None,
        "sys_diag": None,
        "security_exec_refusal": None,
        "raw_capture": None,
        "error_type": None,
        "error": None,
    }

    if not target_com:
        result["skipped"] = True
        result["error"] = "crowpanel_com_port_not_found_under_kalea_hub"
        return result

    try:
        from src.adapters.crowpanel import CrowPanel
    except Exception as exc:
        result["error_type"] = type(exc).__name__
        result["error"] = f"cannot_import_crowpanel_adapter: {exc}"
        return result

    candidates, psk_notes = _discover_crowpanel_psks(explicit_psk=psk)
    if psk_notes:
        result["psk_discovery_notes"] = psk_notes

    # Even when no local PSK is present, open the port to honestly capture OB-DIAG v5 selftest + agent.hello.
    if not candidates:
        ser = None
        try:
            ser = _open_serial_port(target_com, baudrate=baudrate, timeout=0.05, write_timeout=1.0, no_reset=True)
            bridge = _SerialTcpLoopbackBridge(ser)
            cap = bridge.wait_for_sync_and_hello(
                passive_wait_s=passive_wait_s,
                reset_wait_s=reset_wait_s,
                allow_reset=allow_reset,
            )
            cap.pop("_initial_frame_bytes", None)
            result["raw_capture"] = cap
        except Exception as exc:
            result["error_type"] = type(exc).__name__
            result["error"] = f"serial_capture_error: {exc}"
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
        result["auth_blocked"] = True
        if not result["error"]:
            result["error_type"] = "BridgeAuthError"
            result["error"] = "No valid local PSK (>=16 chars) found in Vault or OPENBRIDGE_*_PSK environment"
        return result

    last_raw_capture: dict[str, Any] | None = None
    last_err: str | None = None
    last_err_type: str | None = None
    auth_blocked = False

    for psk_source, psk_val in candidates:
        ser = None
        loop_bridge = None
        panel = None
        try:
            ser = _open_serial_port(target_com, baudrate=baudrate, timeout=0.05, write_timeout=1.0, no_reset=True)
            loop_bridge = _SerialTcpLoopbackBridge(ser)
            cap = loop_bridge.wait_for_sync_and_hello(
                passive_wait_s=passive_wait_s,
                reset_wait_s=reset_wait_s,
                allow_reset=allow_reset,
            )
            initial_bytes = cap.pop("_initial_frame_bytes", b"")
            last_raw_capture = cap
            result["raw_capture"] = cap
            result["psk_source"] = psk_source

            if not cap.get("ob_ser_sync_seen"):
                last_err_type = "TimeoutError"
                last_err = f"Timed out waiting for OB-SER-SYNC on {target_com}"
                break

            panel = CrowPanel(psk_val, "127.0.0.1", port=0, require_sealed=True).start()
            bound_port = panel._listener.getsockname()[1]
            loop_bridge.start_pump(bound_port, initial_bytes=initial_bytes)

            deadline = time.monotonic() + max(1.0, handshake_timeout_s)
            while not panel.connected() and panel.last_error is None and time.monotonic() < deadline:
                time.sleep(0.02)

            if not panel.connected():
                err_msg = panel.last_error or f"Timed out waiting for CrowPanel v5 sealed handshake on {target_com}"
                last_err = err_msg
                last_err_type = "BridgeAuthError" if _is_auth_error_text(err_msg) else "TimeoutError"
                if _is_auth_error_text(err_msg):
                    auth_blocked = True
                    continue
                break

            hello = dict(panel.hello or {})
            result["handshake"] = {
                "ok": panel.channel == "sealed",
                "agent_id": hello.get("agent_id"),
                "version": hello.get("version"),
                "arch": hello.get("arch"),
                "channel": panel.channel,
                "v5_selftest": cap.get("v5_selftest"),
            }
            if panel.channel != "sealed":
                last_err_type = "ValueError"
                last_err = f"Expected v5 sealed channel, got '{panel.channel}'"
                break

            # 1. sys.ping latency measurement (n=5..10)
            n_pings = max(1, min(int(ping_count), 20))
            pings_ms: list[float] = []
            last_pong: dict[str, Any] = {}
            for _ in range(n_pings):
                t0 = time.perf_counter()
                last_pong = panel.call("sys.ping")
                pings_ms.append((time.perf_counter() - t0) * 1000.0)
            ping_stats = _compute_latency_stats(pings_ms)
            if isinstance(last_pong, dict) and "uptime_ms" in last_pong:
                ping_stats["uptime_ms"] = last_pong.get("uptime_ms")
            result["ping"] = ping_stats

            # 2. panel.info
            info = panel.info()
            result["panel_info"] = {
                "fw": info.get("fw") if isinstance(info, dict) else None,
                "transport": info.get("transport") if isinstance(info, dict) else None,
                "features": info.get("features") if isinstance(info, dict) else None,
                "raw": redact_data(info),
            }

            # Optional sys.diag for additional v5 selftest / runtime details
            try:
                diag = panel.call("sys.diag")
                result["sys_diag"] = redact_data(diag)
                if (
                    result["handshake"]["v5_selftest"] is None
                    and isinstance(diag, dict)
                    and "v5_selftest" in diag
                ):
                    result["handshake"]["v5_selftest"] = diag.get("v5_selftest")
            except Exception as exc:
                result["sys_diag"] = {"unavailable": f"{type(exc).__name__}: {exc}"}

            # 3. Client/host security refusal check on exec.run and run_job
            exec_refusal: dict[str, Any] = {
                "attempted": True,
                "exec_run_blocked": False,
                "run_job_blocked": False,
                "blocked": False,
                "error_type": None,
                "error": None,
            }
            try:
                panel.call("exec.run", {"command": "whoami"})
                exec_refusal["error"] = "SECURITY_FAILURE: exec.run was not refused"
            except Exception as exc:
                exec_refusal["exec_run_blocked"] = True
                exec_refusal["error_type"] = type(exc).__name__
                exec_refusal["error"] = str(exc)

            try:
                panel.run_job("whoami", "cmd", 5)
                exec_refusal["error"] = "SECURITY_FAILURE: run_job was not refused"
            except Exception:
                exec_refusal["run_job_blocked"] = True

            exec_refusal["blocked"] = bool(
                exec_refusal["exec_run_blocked"] and exec_refusal["run_job_blocked"]
            )
            result["security_exec_refusal"] = exec_refusal

            # 4. Optional callback on the active authenticated v5 sealed session (e.g. inter-device routing)
            if post_connect_fn is not None:
                post_connect_fn(panel, info if isinstance(info, dict) else {})

            result["ok"] = bool(
                result["handshake"]["ok"]
                and ping_stats["n"] == n_pings
                and isinstance(info, dict)
                and exec_refusal["blocked"]
            )
            result["auth_blocked"] = False
            result["error"] = None
            result["error_type"] = None
            return result
        except Exception as exc:
            last_err_type = type(exc).__name__
            last_err = str(exc)
            if _is_auth_error_text(last_err):
                auth_blocked = True
                continue
            break
        finally:
            if loop_bridge is not None:
                loop_bridge.close()
            if panel is not None:
                try:
                    panel.close()
                except Exception:
                    pass
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass

    result["raw_capture"] = last_raw_capture
    result["auth_blocked"] = auth_blocked
    result["error_type"] = last_err_type
    result["error"] = last_err
    return result


def bench_airgradient_serial_through_hub(
    inventory: dict[str, Any] | None = None,
    com_port: str | None = None,
    capture_s: float = 6.0,
    baudrate: int = 115200,
) -> dict[str, Any]:
    """Capture and parse AirGradient ONE (303A:1001, ESP32-C3) JSON telemetry non-destructively via Kalea hub."""
    inv = inventory if inventory is not None else inventory_downstream_ports()
    port_entry = _find_com_port_by_vid_pid(inv, "303A", ("1001",))
    target_com = com_port or (port_entry.get("com_port") if port_entry else None)

    result: dict[str, Any] = {
        "partner": PARTNER_NAME,
        "device": "AirGradient ONE",
        "com_port": target_com,
        "vid": (port_entry.get("vid") if port_entry else "303A") if target_com else None,
        "pid": (port_entry.get("pid") if port_entry else "1001") if target_com else None,
        "tier": port_entry.get("tier") if port_entry else None,
        "hub_bus": port_entry.get("hub_bus") if port_entry else None,
        "pyserial_location": port_entry.get("pyserial_location") if port_entry else None,
        "non_destructive_no_reset": True,
        "capture_s": capture_s,
        "ok": False,
        "skipped": False,
        "open_ok": False,
        "bytes_read": 0,
        "lines_captured": 0,
        "json_objects_count": 0,
        "telemetry_received": False,
        "model_identification": {
            "mcu": "ESP32-C3/S3/C6 (303A:1001)",
            "model": "Espressif USB Serial (303A:1001)",
            "firmware_version": None,
            "evidence": [],
        },
        "local_connection_status": {
            "disableCloudConnection": None,
            "mode": "unknown",
            "wifi_rssi_dbm": None,
            "config_fields_seen": [],
        },
        "active_sensors": [],
        "latest_measurements": {},
        "json_objects": [],
        "sample_lines": [],
        "error": None,
    }

    if not target_com:
        result["skipped"] = True
        result["error"] = "airgradient_com_port_not_found_under_kalea_hub"
        return result

    ser = None
    chunks: list[bytes] = []
    try:
        ser = _open_serial_port(target_com, baudrate=baudrate, timeout=0.2, write_timeout=0.5, no_reset=True)
        result["open_ok"] = True
        deadline = time.monotonic() + max(0.3, capture_s)
        while time.monotonic() < deadline:
            data = _read_serial_chunk_fast(ser, 512)
            if data:
                chunks.append(data)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result
    finally:
        if ser is not None:
            try:
                ser.close()
            except Exception:
                pass

    raw = b"".join(chunks)
    result["bytes_read"] = len(raw)
    text = raw.decode("utf-8", errors="replace")
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    result["lines_captured"] = len(raw_lines)

    redacted_lines: list[str] = []
    redacted_objs: list[dict[str, Any]] = []
    evidence: list[str] = []
    sensors_set: set[str] = set()
    measurements: dict[str, Any] = {}
    config_keys: set[str] = set()
    disable_cloud: bool | None = None
    wifi_rssi: int | None = None
    fw_version: str | None = None
    saw_esp32c3 = False
    saw_i9psl = False
    saw_airgradient = False

    sensor_json_map: tuple[tuple[tuple[str, ...], str, str], ...] = (
        (("rco2", "co2"), "co2", "co2_ppm"),
        (("pm02Compensated", "pm02", "pm25", "pm2_5"), "pm25", "pm25_ugm3"),
        (("pm01", "pm1"), "pm1", "pm1_ugm3"),
        (("pm10",), "pm10", "pm10_ugm3"),
        (("pm003Count", "pm003_count"), "pm_particle_count", "pm003_count"),
        (("atmpCompensated", "atmp", "temperature", "temp"), "temperature", "temperature_c"),
        (("rhumCompensated", "rhum", "humidity"), "humidity", "humidity_pct"),
        (("tvocIndex", "tvoc_index", "tvoc"), "tvoc", "tvoc_index"),
        (("noxIndex", "nox_index", "nox"), "nox", "nox_index"),
    )
    known_config_keys = {
        "disableCloudConnection",
        "country",
        "pmStandard",
        "ledBarMode",
        "temperatureUnit",
        "configurationControl",
        "postDataToAirGradient",
        "mqttBrokerUrl",
        "model",
        "abcDays",
        "noxLearningOffset",
        "tvocLearningOffset",
    }

    for ln in raw_lines:
        red_ln = _redact_telemetry_line(ln)
        if len(redacted_lines) < 30:
            redacted_lines.append(red_ln[:300])

        low = ln.lower()
        if "esp32-c3" in low or "esp32c3" in low:
            saw_esp32c3 = True
        if "i-9psl" in low or "one_v9" in low:
            saw_i9psl = True
            saw_airgradient = True
        if "airgradient" in low:
            saw_airgradient = True

        # Detect text-only sensor/status clues
        if "s8" in low or "co2" in low or "rco2" in low:
            if re.search(r"\b(co2|rco2|senseair|s8)\b", low):
                sensors_set.add("co2")
        if re.search(r"\b(pms5003|pm2\.5|pm02)\b", low):
            sensors_set.add("pm25")
        if re.search(r"\b(sht4|temperature|atmp)\b", low):
            sensors_set.add("temperature")
        if re.search(r"\b(sht4|humidity|rhum)\b", low):
            sensors_set.add("humidity")
        if re.search(r"\b(sgp41|tvoc)\b", low):
            sensors_set.add("tvoc")
        if re.search(r"\b(sgp41|nox)\b", low):
            sensors_set.add("nox")

        m_cloud = re.search(r"disableCloudConnection[\"']?\s*[:=]\s*(true|false)", ln, re.IGNORECASE)
        if m_cloud:
            disable_cloud = m_cloud.group(1).lower() == "true"
            config_keys.add("disableCloudConnection")

        m_fw = re.search(r"(?:firmware(?:\s+version)?|fw)\s*[:=]\s*([0-9]+\.[0-9]+[^\s,}]*)", ln, re.IGNORECASE)
        if m_fw and not fw_version:
            fw_version = m_fw.group(1).strip("\"'")

        for obj in _extract_json_objects_from_line(ln):
            red_obj = _redact_telemetry_obj(obj)
            if len(redacted_objs) < 20:
                redacted_objs.append(red_obj)

            for ck in known_config_keys:
                if ck in obj:
                    config_keys.add(ck)
            if isinstance(obj.get("disableCloudConnection"), bool):
                disable_cloud = obj["disableCloudConnection"]
                saw_airgradient = True
            if isinstance(obj.get("wifi"), (int, float)) and not isinstance(obj.get("wifi"), bool):
                wifi_rssi = int(obj["wifi"])
            for fk in ("firmware", "firmwareVersion", "fw"):
                if isinstance(obj.get(fk), str) and obj[fk].strip() and not fw_version:
                    fw_version = obj[fk].strip()
            if isinstance(obj.get("model"), str):
                ml = obj["model"].lower()
                if "i-9psl" in ml or "one" in ml:
                    saw_i9psl = True
                    saw_airgradient = True

            ag_metric_hits = 0
            for raw_keys, sensor_name, out_key in sensor_json_map:
                for rk in raw_keys:
                    val = obj.get(rk)
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        sensors_set.add(sensor_name)
                        measurements[out_key] = val
                        if rk in ("rco2", "pm02", "atmp", "rhum", "tvocIndex", "noxIndex"):
                            ag_metric_hits += 1
                        break
            if ag_metric_hits >= 2:
                saw_airgradient = True
                saw_i9psl = True

    if saw_esp32c3 or saw_i9psl or saw_airgradient:
        result["model_identification"]["mcu"] = "ESP32-C3"
    if saw_i9psl:
        result["model_identification"]["model"] = "AirGradient ONE I-9PSL"
    elif saw_airgradient:
        result["model_identification"]["model"] = "AirGradient ONE"
    result["model_identification"]["firmware_version"] = fw_version
    if saw_i9psl:
        evidence.append("AirGradient ONE I-9PSL schema/banner matched")
    elif saw_airgradient:
        evidence.append("AirGradient config/banner matched")
    if saw_esp32c3:
        evidence.append("ESP32-C3 string observed on serial")
    evidence.append("USB VID_303A&PID_1001 under Kalea VL822 hub")
    result["model_identification"]["evidence"] = evidence

    mode = "unknown"
    if disable_cloud is True:
        mode = "local_only"
    elif disable_cloud is False:
        mode = "cloud_enabled"
    result["local_connection_status"] = {
        "disableCloudConnection": disable_cloud,
        "mode": mode,
        "wifi_rssi_dbm": wifi_rssi,
        "config_fields_seen": sorted(config_keys),
    }
    result["active_sensors"] = sorted(sensors_set)
    result["latest_measurements"] = measurements
    result["json_objects_count"] = len(redacted_objs)
    result["json_objects"] = redacted_objs
    result["sample_lines"] = redacted_lines
    result["telemetry_received"] = bool(redacted_objs or raw_lines)
    result["ok"] = True
    return result


def _sanitize_panel_id(raw: str, used: set[str]) -> str:
    """Produce a unique CrowPanel-valid id matching ^[a-z0-9_-]{1,24}$."""
    base = re.sub(r"[^a-z0-9_-]+", "-", (raw or "dev").lower()).strip("-_")
    if not base:
        base = "dev"
    base = base[:24]
    cand = base
    n = 2
    while cand in used:
        suffix = f"-{n}"
        cand = f"{base[: 24 - len(suffix)]}{suffix}"
        n += 1
    used.add(cand)
    return cand


def _normalize_device_state(raw_state: Any) -> str:
    if isinstance(raw_state, bool):
        return "online" if raw_state else "offline"
    s = str(raw_state or "").strip().lower()
    if s in ("online", "ok", "connected", "reachable", "ready", "up", "active", "started", "début", "debut", "démarré"):
        return "online"
    if s in ("offline", "disconnected", "down", "stopped", "unavailable", "déconnecté"):
        return "offline"
    if s in ("busy", "syncing"):
        return "busy"
    if s in ("error", "degraded", "failed", "fault"):
        return "error"
    return "unknown"


def _extract_openbridge_cli_devices(parsed_json: Any, source_label: str) -> list[dict[str, Any]]:
    """Normalize OpenBridge CLI JSON output (devices list / devices discover) into device dicts."""
    raw_items: list[dict[str, Any]] = []
    if isinstance(parsed_json, list):
        raw_items = [x for x in parsed_json if isinstance(x, dict)]
    elif isinstance(parsed_json, dict):
        for key in ("devices", "discovered", "items", "results", "candidates", "agents"):
            val = parsed_json.get(key)
            if isinstance(val, list):
                raw_items.extend(x for x in val if isinstance(x, dict))
        if not raw_items:
            for k, v in parsed_json.items():
                if isinstance(v, dict) and any(f in v for f in ("name", "kind", "type", "adapter", "status", "state")):
                    item = dict(v)
                    item.setdefault("id", k)
                    raw_items.append(item)

    normalized: list[dict[str, Any]] = []
    for item in raw_items:
        did = str(
            item.get("id")
            or item.get("device_id")
            or item.get("alias")
            or item.get("name")
            or item.get("model")
            or ""
        ).strip()
        name = str(
            item.get("name")
            or item.get("label")
            or item.get("display_name")
            or item.get("model")
            or did
        ).strip()
        if not did and not name:
            continue
        kind = str(
            item.get("kind")
            or item.get("type")
            or item.get("adapter")
            or item.get("driver")
            or "device"
        ).strip()
        state_raw = item.get("state")
        if state_raw is None:
            state_raw = item.get("status")
        if state_raw is None and "online" in item:
            state_raw = item.get("online")
        if state_raw is None and "reachable" in item:
            state_raw = item.get("reachable")
        state = _normalize_device_state(state_raw) if state_raw is not None else "online"

        detail_parts = []
        for dk in ("model", "transport", "protocol", "role", "via"):
            dv = item.get(dk)
            if dv and isinstance(dv, (str, int, float)):
                detail_parts.append(str(dv))
        if not detail_parts:
            detail_parts.append(source_label)
        normalized.append({
            "id": did or name,
            "name": name or did,
            "kind": kind,
            "state": state,
            "detail": redact_serial_or_mac(" ".join(detail_parts))[:64],
            "sources": [source_label],
            "via_kalea_hub": False,
        })
    return normalized


def _correlate_openbridge_and_hub_devices(
    topology: dict[str, Any],
    inventory: dict[str, Any],
    openbridge_live: dict[str, Any] | None = None,
    airgradient_result: dict[str, Any] | None = None,
    crowpanel_result: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Correlate OpenBridge CLI devices with Kalea VL822 hub USB devices and build CrowPanel payload."""
    correlated: list[dict[str, Any]] = []
    by_norm_key: dict[str, dict[str, Any]] = {}

    # 1. OpenBridge CLI devices (devices list + devices discover)
    checks = (openbridge_live or {}).get("checks") or {}
    for check_key in ("devices_list", "devices_discover"):
        parsed_json = (checks.get(check_key) or {}).get("json")
        for dev in _extract_openbridge_cli_devices(parsed_json, check_key):
            norm = re.sub(r"[^a-z0-9]+", "", (dev["id"] or dev["name"]).lower())
            if norm in by_norm_key:
                existing = by_norm_key[norm]
                for src in dev["sources"]:
                    if src not in existing["sources"]:
                        existing["sources"].append(src)
                if existing["state"] == "unknown" and dev["state"] != "unknown":
                    existing["state"] = dev["state"]
            else:
                by_norm_key[norm] = dev
                correlated.append(dev)

    # 2. Kalea VL822 hub USB devices (from downstream inventory + present notable PnP devices)
    usb_groups: dict[tuple[str, str, bool, str], dict[str, Any]] = {}

    def _add_usb_entry(
        vid: str | None,
        pid: str | None,
        friendly_name: str,
        category: str,
        under_hub: bool,
        tier: str,
        hub_bus: str | None,
        com_port: str | None,
        negotiated_speed: str | None = None,
    ) -> None:
        if not vid or not pid:
            return
        vid_u, pid_u = vid.upper(), pid.upper()
        if vid_u == VL822_VID and pid_u in VL822_PIDS:
            return
        group_key = (vid_u, pid_u, under_hub, com_port or "")
        if group_key in usb_groups:
            grp = usb_groups[group_key]
            grp["interface_count"] += 1
            if category and category not in grp["categories"]:
                grp["categories"].append(category)
            if negotiated_speed and not grp.get("negotiated_speed"):
                grp["negotiated_speed"] = negotiated_speed
            return
        known = KNOWN_USB_DEVICES.get((vid_u, pid_u), {})
        usb_groups[group_key] = {
            "id": known.get("id") or f"usb-{vid_u.lower()}-{pid_u.lower()}",
            "name": known.get("name") or (friendly_name or f"USB {vid_u}:{pid_u}"),
            "kind": known.get("kind") or (category or "usb"),
            "vid": vid_u,
            "pid": pid_u,
            "under_kalea_hub": under_hub,
            "tier": tier,
            "hub_bus": hub_bus,
            "com_port": com_port,
            "negotiated_speed": negotiated_speed,
            "categories": [category] if category else [],
            "interface_count": 1,
        }

    for d in inventory.get("all_downstream") or []:
        _add_usb_entry(
            vid=d.get("vid"),
            pid=d.get("pid"),
            friendly_name=str(d.get("friendly_name") or ""),
            category=str(d.get("category") or "other"),
            under_hub=True,
            tier=str(d.get("tier") or "tier-1"),
            hub_bus=d.get("hub_bus"),
            com_port=d.get("com_port"),
            negotiated_speed=d.get("negotiated_speed"),
        )

    # Also check present PnP rows for known ecosystem peripherals even if outside hub
    parent_map = topology.get("parent_map") or {}
    hub_tiers = topology.get("hub_tiers") or {}
    for rec in topology.get("_pnp_rows") or []:
        if not bool(rec.get("Present", False)):
            continue
        iid = _norm_id(rec.get("InstanceId"))
        vid, pid = parse_usb_vid_pid(iid)
        if not vid or not pid or (vid, pid) not in KNOWN_USB_DEVICES:
            continue
        tinfo = classify_device_tier(iid, parent_map, hub_tiers)
        # Skip if already added under hub with same VID:PID
        if any(g["vid"] == vid and g["pid"] == pid and g["under_kalea_hub"] == tinfo["under_kalea_hub"] for g in usb_groups.values()):
            continue
        fname = str(rec.get("FriendlyName") or "")
        com_m = _COM_PORT_RE.search(fname)
        _add_usb_entry(
            vid=vid,
            pid=pid,
            friendly_name=fname,
            category=_classify_device_category(rec),
            under_hub=bool(tinfo["under_kalea_hub"]),
            tier=str(tinfo["tier"]),
            hub_bus=tinfo.get("hub_bus"),
            com_port=com_m.group(1).upper() if com_m else None,
        )

    # Merge USB entries into correlated list (correlating AirGradient & CrowPanel with CLI entries)
    for grp in usb_groups.values():
        vid, pid = grp["vid"], grp["pid"]
        matched_cli: dict[str, Any] | None = None
        if (vid, pid) == ("303A", "1001"):
            for c in correlated:
                blob = f"{c.get('id', '')} {c.get('name', '')} {c.get('kind', '')}".lower()
                if "airgradient" in blob:
                    matched_cli = c
                    break
        elif (vid, pid) in (("1A86", "7522"), ("1A86", "7523")):
            for c in correlated:
                blob = f"{c.get('id', '')} {c.get('name', '')} {c.get('kind', '')}".lower()
                if "crowpanel" in blob:
                    matched_cli = c
                    break

        usb_src = "kalea_hub_usb" if grp["under_kalea_hub"] else "host_usb"
        detail_bits = [f"{vid}:{pid}"]
        if grp.get("com_port"):
            detail_bits.append(grp["com_port"])
        if grp["under_kalea_hub"]:
            detail_bits.append(f"kalea/{grp['tier']}")
        if grp.get("negotiated_speed"):
            detail_bits.append(str(grp["negotiated_speed"]))

        if (vid, pid) == ("303A", "1001") and isinstance(airgradient_result, dict) and airgradient_result.get("ok"):
            loc_mode = (airgradient_result.get("local_connection_status") or {}).get("mode")
            if loc_mode and loc_mode != "unknown":
                detail_bits.append(loc_mode)
            meas = airgradient_result.get("latest_measurements") or {}
            if "co2_ppm" in meas:
                detail_bits.append(f"CO2={meas['co2_ppm']}")
        if (vid, pid) in (("1A86", "7522"), ("1A86", "7523")) and isinstance(crowpanel_result, dict):
            hs = crowpanel_result.get("handshake") or {}
            if hs.get("channel") == "sealed":
                detail_bits.append("v5-sealed")

        if matched_cli is not None:
            if usb_src not in matched_cli["sources"]:
                matched_cli["sources"].append(usb_src)
            matched_cli["via_kalea_hub"] = bool(grp["under_kalea_hub"])
            matched_cli["vid"] = vid
            matched_cli["pid"] = pid
            matched_cli["tier"] = grp["tier"]
            matched_cli["com_port"] = grp.get("com_port")
            matched_cli["detail"] = redact_serial_or_mac(" ".join(detail_bits))[:64]
        else:
            correlated.append({
                "id": grp["id"],
                "name": grp["name"],
                "kind": grp["kind"],
                "state": "online",
                "detail": redact_serial_or_mac(" ".join(detail_bits))[:64],
                "sources": [usb_src],
                "via_kalea_hub": bool(grp["under_kalea_hub"]),
                "vid": vid,
                "pid": pid,
                "tier": grp["tier"],
                "hub_bus": grp.get("hub_bus"),
                "com_port": grp.get("com_port"),
                "negotiated_speed": grp.get("negotiated_speed"),
            })

    # 3. Build CrowPanel-compatible devices payload (max 12, starting with Kalea VL822 hub summary)
    used_ids: set[str] = set()
    panel_devices: list[dict[str, Any]] = []
    if topology.get("hub_detected"):
        mode_str = str(topology.get("negotiated_mode") or "UNKNOWN")
        casc_str = "cascade" if topology.get("cascade_detected") else "single"
        panel_devices.append({
            "id": _sanitize_panel_id("kalea-vl822-hub", used_ids),
            "name": "Kalea VL822 Hub",
            "kind": "hub",
            "state": "online",
            "detail": f"{mode_str} {casc_str}"[:40],
        })

    for dev in correlated:
        if len(panel_devices) >= 12:
            break
        panel_devices.append({
            "id": _sanitize_panel_id(str(dev.get("id") or dev.get("name") or "dev"), used_ids),
            "name": str(dev.get("name") or dev.get("id") or "Device").replace("\x00", "")[:24],
            "kind": str(dev.get("kind") or "device").replace("\x00", "")[:12],
            "state": _normalize_device_state(dev.get("state")),
            "detail": redact_serial_or_mac(str(dev.get("detail") or "")).replace("\x00", "")[:40],
        })

    return correlated, panel_devices


def _execute_crowpanel_routing(
    panel: Any,
    panel_info: dict[str, Any] | None,
    panel_devices: list[dict[str, Any]],
    title: str = "OpenBridge + Kalea Hub",
) -> dict[str, Any]:
    """Execute non-destructive inter-device push (panel.set_devices, fallback panel.set_tiles) on CrowPanel."""
    clean_title = title[:40]
    devices_slice = panel_devices[:12]
    features: set[str] = set()
    if isinstance(panel_info, dict) and isinstance(panel_info.get("features"), (list, tuple, set)):
        features = {str(f).lower() for f in panel_info["features"]}

    result: dict[str, Any] = {
        "attempted": True,
        "ok": False,
        "auth_blocked": False,
        "method_used": None,
        "latency_ms": None,
        "devices_sent": len(devices_slice),
        "payload_devices": devices_slice,
        "response": None,
        "fallback_attempted": False,
        "error": None,
    }
    if not devices_slice:
        result["attempted"] = False
        result["error"] = "no_correlated_devices_to_route"
        return result

    try_set_devices = (not features) or ("devices" in features)
    if try_set_devices:
        try:
            t0 = time.perf_counter()
            resp = panel.set_devices(devices_slice, title=clean_title)
            result["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
            result["method_used"] = "panel.set_devices"
            result["response"] = redact_data(resp)
            result["ok"] = bool(isinstance(resp, dict) and resp.get("ok") is True)
            if result["ok"]:
                return result
        except Exception as exc:
            result["error"] = f"panel.set_devices: {type(exc).__name__}: {exc}"

    result["fallback_attempted"] = True
    tiles = [
        {"id": d["id"][:24], "label": d["name"][:24], "state": d["state"][:16]}
        for d in devices_slice[:8]
    ]
    try:
        t0 = time.perf_counter()
        resp = panel.set_tiles(clean_title, tiles)
        result["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        result["method_used"] = "panel.set_tiles"
        result["response"] = redact_data(resp)
        result["ok"] = bool(isinstance(resp, dict) and resp.get("ok") is True)
        if result["ok"]:
            result["error"] = None
    except Exception as exc:
        prev = f"{result['error']}; " if result["error"] else ""
        result["error"] = f"{prev}panel.set_tiles: {type(exc).__name__}: {exc}"
    return result


def bench_interdevice_through_hub(
    topology: dict[str, Any] | None = None,
    inventory: dict[str, Any] | None = None,
    openbridge_live: dict[str, Any] | None = None,
    airgradient_result: dict[str, Any] | None = None,
    crowpanel_result: dict[str, Any] | None = None,
    routing_result: dict[str, Any] | None = None,
    run_discover: bool = True,
    psk: str | None = None,
    allow_reset: bool = True,
) -> dict[str, Any]:
    """Correlate all OpenBridge & Kalea hub devices and execute non-destructive CrowPanel inter-device routing."""
    topo = topology if topology is not None else probe_vl822_topology()
    inv = inventory if inventory is not None else inventory_downstream_ports(topo)
    ob_live = (
        openbridge_live
        if openbridge_live is not None
        else bench_openbridge_live_through_hub(run_discover=run_discover)
    )

    correlated, panel_devices = _correlate_openbridge_and_hub_devices(
        topology=topo,
        inventory=inv,
        openbridge_live=ob_live,
        airgradient_result=airgradient_result,
        crowpanel_result=crowpanel_result,
    )

    routing: dict[str, Any]
    if routing_result is not None:
        routing = routing_result
    elif crowpanel_result is not None and (crowpanel_result.get("auth_blocked") or crowpanel_result.get("skipped")):
        routing = {
            "attempted": False,
            "ok": False,
            "auth_blocked": bool(crowpanel_result.get("auth_blocked")),
            "method_used": None,
            "devices_sent": 0,
            "payload_devices": panel_devices,
            "response": None,
            "error_type": crowpanel_result.get("error_type"),
            "error": crowpanel_result.get("error"),
            "raw_capture": crowpanel_result.get("raw_capture"),
        }
    else:
        holder: dict[str, Any] = {}

        def _push_cb(panel: Any, info: dict[str, Any]) -> None:
            holder["result"] = _execute_crowpanel_routing(panel, info, panel_devices)

        cp_res = bench_crowpanel_v5_through_hub(
            inventory=inv,
            psk=psk,
            ping_count=1,
            allow_reset=allow_reset,
            post_connect_fn=_push_cb,
        )
        if "result" in holder:
            routing = holder["result"]
        else:
            routing = {
                "attempted": not bool(cp_res.get("skipped")),
                "ok": False,
                "auth_blocked": bool(cp_res.get("auth_blocked")),
                "method_used": None,
                "devices_sent": 0,
                "payload_devices": panel_devices,
                "response": None,
                "error_type": cp_res.get("error_type"),
                "error": cp_res.get("error"),
                "raw_capture": cp_res.get("raw_capture"),
            }

    return {
        "partner": PARTNER_NAME,
        "hub_summary": {
            "hub_detected": bool(topo.get("hub_detected")),
            "cascade_detected": bool(topo.get("cascade_detected")),
            "hs_only_fallback": bool(topo.get("hs_only_fallback")),
            "negotiated_mode": topo.get("negotiated_mode"),
        },
        "correlated_count": len(correlated),
        "via_kalea_hub_count": sum(1 for d in correlated if d.get("via_kalea_hub")),
        "correlated_devices": correlated,
        "routing_test": routing,
        "ok": bool(routing.get("ok")),
    }


def _find_usb_volumes_under_kalea() -> list[str]:
    """Discover mounted drive roots belonging to USB storage devices under the Kalea hub (Windows)."""
    if sys.platform != "win32":
        return []
    D = chr(36)
    ps = "\n".join([
        f"{D}ErrorActionPreference = 'SilentlyContinue'",
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}out = @()",
        f"foreach ({D}d in (Get-Disk | Where-Object {{ {D}_.BusType -eq 'USB' }})) {{",
        f"  {D}parts = Get-Partition -DiskNumber {D}d.Number | Where-Object {{ {D}_.DriveLetter }}",
        f"  foreach ({D}p in {D}parts) {{ {D}out += ([string]{D}p.DriveLetter + ':\\') }}",
        "}",
        f"ConvertTo-Json -InputObject @({D}out) -Compress",
    ])
    rc, out, _ = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=20)
    out = out or ""
    if rc != 0 or not out.strip():
        return []
    try:
        raw = json.loads(out.strip())
        return raw if isinstance(raw, list) else ([raw] if isinstance(raw, str) else [])
    except json.JSONDecodeError:
        return []


def bench_storage_readonly_through_hub(
    drive_or_path: str | None = None,
    sample_mib: int = 16,
    allow_temp_write: bool = False,
) -> dict[str, Any]:
    """Strictly safe storage test through the Kalea hub (read-only by default, optional isolated temp file)."""
    target = drive_or_path
    if not target:
        inv = inventory_downstream_ports()
        if not inv.get("storage_devices"):
            return {
                "partner": PARTNER_NAME,
                "skipped": True,
                "reason": "no_usb_storage_detected_under_kalea_hub",
            }
        vols = _find_usb_volumes_under_kalea()
        if not vols:
            return {
                "partner": PARTNER_NAME,
                "skipped": True,
                "reason": "usb_storage_present_but_no_mounted_drive_letter",
                "storage_devices": inv["storage_devices"],
            }
        target = vols[0]

    safe_root = Path(validate_safe_path(target, allow_readonly=True))
    if not safe_root.exists():
        return {"partner": PARTNER_NAME, "ok": False, "error": f"Target path does not exist: {safe_root}"}

    usage = shutil.disk_usage(str(safe_root))
    report: dict[str, Any] = {
        "partner": PARTNER_NAME,
        "target": str(safe_root),
        "mode": "isolated_temp_file_integrity" if allow_temp_write else "readonly_file_scan",
        "disk_usage_bytes": {"total": usage.total, "used": usage.used, "free": usage.free},
        "ok": False,
    }

    if not allow_temp_write:
        # Strictly read-only: sample existing regular files up to sample_mib without touching disk metadata/content
        max_bytes = max(1, sample_mib) * 1024 * 1024
        bytes_read = 0
        files_sampled = 0
        digest = hashlib.sha256()
        t0 = time.perf_counter()
        candidates: list[Path] = []
        if safe_root.is_file():
            candidates = [safe_root]
        else:
            try:
                for entry in safe_root.iterdir():
                    if entry.is_file() and not entry.name.startswith("."):
                        candidates.append(entry)
                    if len(candidates) >= 32:
                        break
            except OSError as exc:
                report["error"] = f"Directory listing failed: {exc}"
                return report

        for fpath in candidates:
            if bytes_read >= max_bytes:
                break
            try:
                with open(fpath, "rb") as fh:
                    while bytes_read < max_bytes:
                        chunk = fh.read(min(1024 * 1024, max_bytes - bytes_read))
                        if not chunk:
                            break
                        digest.update(chunk)
                        bytes_read += len(chunk)
                files_sampled += 1
            except OSError:
                continue
        dt = max(time.perf_counter() - t0, 1e-6)
        report["ok"] = True
        report["files_sampled"] = files_sampled
        report["bytes_read"] = bytes_read
        report["read_mib_s"] = round((bytes_read / (1024 * 1024)) / dt, 2) if bytes_read else 0.0
        report["sha256_sample"] = digest.hexdigest() if bytes_read else None
        if bytes_read == 0:
            report["note"] = "No readable top-level files found; pass --allow-temp-write to test isolated temp file."
        return report

    # Isolated temporary write + SHA-256 readback inside <target>/_ob_kalea_bench/
    if usage.free < MIN_FREE_BYTES:
        report["error"] = f"Insufficient free space ({usage.free} < {MIN_FREE_BYTES} bytes)"
        return report

    bench_dir = safe_root / SAFE_BENCH_DIR if safe_root.is_dir() else safe_root.parent / SAFE_BENCH_DIR
    temp_file = Path(validate_safe_path(str(bench_dir / "kalea_hub_probe.bin"), allow_readonly=False))
    bench_dir.mkdir(parents=True, exist_ok=True)
    chunk_size = 1024 * 1024
    total_chunks = max(1, min(sample_mib, 64))
    pattern = hashlib.sha256(b"kalea-vl822-openbridge").digest() * (chunk_size // 32)
    w_hash, r_hash = hashlib.sha256(), hashlib.sha256()
    try:
        t0 = time.perf_counter()
        with open(temp_file, "wb") as fh:
            for idx in range(total_chunks):
                blk = struct.pack("<I", idx) + pattern[4:]
                fh.write(blk)
                w_hash.update(blk)
            fh.flush()
            os.fsync(fh.fileno())
        w_dt = max(time.perf_counter() - t0, 1e-6)

        t1 = time.perf_counter()
        with open(temp_file, "rb") as fh:
            while True:
                buf = fh.read(chunk_size)
                if not buf:
                    break
                r_hash.update(buf)
        r_dt = max(time.perf_counter() - t1, 1e-6)

        report["ok"] = w_hash.hexdigest() == r_hash.hexdigest()
        report["mib_tested"] = total_chunks
        report["write_mib_s"] = round(total_chunks / w_dt, 2)
        report["read_mib_s"] = round(total_chunks / r_dt, 2)
        report["sha256_match"] = report["ok"]
        return report
    finally:
        try:
            temp_file.unlink(missing_ok=True)
        except OSError:
            pass
        try:
            shutil.rmtree(bench_dir, ignore_errors=True)
        except OSError:
            pass


def _snapshot_downstream_ids() -> tuple[dict[str, dict[str, Any]], set[str]]:
    topo = probe_vl822_topology()
    inv = inventory_downstream_ports(topo)
    devs = {d["instance_id"]: d for d in inv.get("all_downstream", [])}
    coms = {d["com_port"] for d in inv.get("com_ports", []) if d.get("com_port")}
    return devs, coms


def bench_onoff_isolation(
    target_vid: str | None = None,
    target_pid: str | None = None,
    interactive: bool = False,
    poll_s: float = 15.0,
    interval_s: float = 0.75,
) -> dict[str, Any]:
    """Monitor PnP & COM neighbor stability during port ON/OFF switching on the Kalea 7-port hub."""
    tvid = target_vid.upper() if target_vid else None
    tpid = target_pid.upper() if target_pid else None

    def _is_target(dev: dict[str, Any]) -> bool:
        if tvid and (dev.get("vid") or "").upper() != tvid:
            return False
        if tpid and (dev.get("pid") or "").upper() != tpid:
            return False
        return bool(tvid or tpid)

    base_devs, base_coms = _snapshot_downstream_ids()
    if interactive:
        print(
            f"[{PARTNER_NAME} ON/OFF isolation] Baseline captured: "
            f"{len(base_devs)} downstream device(s), COMs={sorted(base_coms)}.",
            flush=True,
        )
        print(
            f"Toggle the target port switch OFF then ON within {poll_s:.0f}s (watching neighbor stability)...",
            flush=True,
        )

    events: list[dict[str, Any]] = []
    neighbor_glitches: list[dict[str, Any]] = []
    prev_devs, prev_coms = dict(base_devs), set(base_coms)
    t_start = time.monotonic()
    deadline = t_start + max(1.0, poll_s)
    polls = 0

    while time.monotonic() < deadline:
        time.sleep(min(interval_s, max(0.1, deadline - time.monotonic())))
        cur_devs, cur_coms = _snapshot_downstream_ids()
        polls += 1
        elapsed = round(time.monotonic() - t_start, 2)

        removed = sorted(set(prev_devs) - set(cur_devs))
        added = sorted(set(cur_devs) - set(prev_devs))
        com_removed = sorted(prev_coms - cur_coms)
        com_added = sorted(cur_coms - prev_coms)

        for iid in removed:
            dev = prev_devs[iid]
            ev = {
                "t_s": elapsed,
                "event": "removed",
                "instance_id": iid,
                "vid": dev.get("vid"),
                "pid": dev.get("pid"),
                "tier": dev.get("tier"),
                "com_port": dev.get("com_port"),
                "is_target": _is_target(dev),
            }
            events.append(ev)
            if (tvid or tpid) and not ev["is_target"]:
                neighbor_glitches.append(ev)

        for iid in added:
            dev = cur_devs[iid]
            ev = {
                "t_s": elapsed,
                "event": "added",
                "instance_id": iid,
                "vid": dev.get("vid"),
                "pid": dev.get("pid"),
                "tier": dev.get("tier"),
                "com_port": dev.get("com_port"),
                "is_target": _is_target(dev),
            }
            events.append(ev)
            if (tvid or tpid) and not ev["is_target"]:
                neighbor_glitches.append(ev)

        if com_removed or com_added:
            events.append({
                "t_s": elapsed,
                "event": "com_change",
                "com_removed": com_removed,
                "com_added": com_added,
            })

        prev_devs, prev_coms = cur_devs, cur_coms

    return {
        "partner": PARTNER_NAME,
        "mode": "interactive" if interactive else "poll_only",
        "poll_s": poll_s,
        "polls_completed": polls,
        "target_filter": {"vid": tvid, "pid": tpid},
        "baseline_downstream_count": len(base_devs),
        "baseline_coms": sorted(base_coms),
        "final_downstream_count": len(prev_devs),
        "final_coms": sorted(prev_coms),
        "events": events,
        "neighbor_glitches": neighbor_glitches,
        "neighbors_isolated": len(neighbor_glitches) == 0,
    }


def query_usb_event_log(minutes: int = 15) -> dict[str, Any]:
    """Collect Windows USB/PnP events (USBHUB3, USBXHCI, Kernel-PnP) over the last N minutes."""
    if sys.platform != "win32":
        return {
            "partner": PARTNER_NAME,
            "ok": False,
            "reason": f"non_windows_platform:{sys.platform}",
            "total_count": 0,
            "error_count": 0,
            "warning_count": 0,
            "reset_or_reenum_count": 0,
            "events": [],
        }

    D = chr(36)
    mins = max(1, int(minutes))
    ps = "\n".join([
        f"{D}ErrorActionPreference = 'Stop'",
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}OutputEncoding = [System.Text.Encoding]::UTF8",
        f"{D}since = (Get-Date).AddMinutes(-{mins})",
        f"{D}providers = @('Microsoft-Windows-USB-USBHUB3','Microsoft-Windows-USB-USBXHCI','Microsoft-Windows-Kernel-PnP')",
        f"{D}all = @()",
        "foreach ($log in @('System', 'Microsoft-Windows-Kernel-PnP/Configuration')) {",
        "  try {",
        f"    {D}ev = @(Get-WinEvent -FilterHashtable @{{LogName={D}log;StartTime={D}since;ProviderName={D}providers}} -MaxEvents 200 -ErrorAction Stop)",
        f"    {D}all += {D}ev",
        "  } catch {",
        f"    if ({D}_.FullyQualifiedErrorId -notmatch 'NoMatchingEventsFound|NoSuchLog') {{ }}",
        "  }",
        "}",
        f"{D}rows = @({D}all | Sort-Object TimeCreated | ForEach-Object {{ [pscustomobject]@{{time={D}_.TimeCreated.ToUniversalTime().ToString('o');id={D}_.Id;level={D}_.Level;provider={D}_.ProviderName;message=if ({D}_.Message) {{ ({D}_.Message -replace '\\s+',' ').Trim() }} else {{ '' }}}} }})",
        f"ConvertTo-Json -InputObject @({D}rows) -Depth 3 -Compress",
    ])
    rc, out, err = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=30)
    out = out or ""
    err = err or ""
    if rc != 0:
        return {
            "partner": PARTNER_NAME,
            "ok": False,
            "error": (err or out).strip()[:300],
            "total_count": 0,
            "error_count": 0,
            "warning_count": 0,
            "reset_or_reenum_count": 0,
            "events": [],
        }

    try:
        raw = json.loads(out.strip()) if out.strip() else []
    except json.JSONDecodeError as exc:
        return {
            "partner": PARTNER_NAME,
            "ok": False,
            "error": f"json_decode_error: {exc}",
            "total_count": 0,
            "error_count": 0,
            "warning_count": 0,
            "reset_or_reenum_count": 0,
            "events": [],
        }
    events = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
    reset_re = re.compile(r"reset|re-?enum|surprise|disconnect|failed|overcurrent|port", re.IGNORECASE)
    for ev in events:
        ev["message"] = str(ev.get("message", ""))[:260]
    return {
        "partner": PARTNER_NAME,
        "ok": True,
        "minutes": mins,
        "total_count": len(events),
        "error_count": sum(1 for e in events if e.get("level") in (1, 2)),
        "warning_count": sum(1 for e in events if e.get("level") == 3),
        "reset_or_reenum_count": sum(1 for e in events if reset_re.search(str(e.get("message", "")))),
        "events": events,
    }


def selftest() -> dict[str, Any]:
    """Run 100% offline self-tests for VL822 topology parsing, anomaly detection, redaction, and guards."""
    # 1. Redaction test
    sample_sensitive = (
        "ESP32 MAC F8:5B:1B:01:47:44 alt AA-BB-CC-11-22-33 "
        "LAN 192.168.1.42 / 10.20.30.40 / 172.16.5.9 mail tester@example.org VID_2109&PID_0822"
    )
    redacted = redact_serial_or_mac(sample_sensitive)
    assert "f8:5b:1b:xx:xx:xx" in redacted, f"MAC colon redaction failed: {redacted}"
    assert "aa:bb:cc:xx:xx:xx" in redacted, f"MAC hyphen redaction failed: {redacted}"
    assert "192.168.x.x" in redacted and "192.168.1.42" not in redacted
    assert "10.x.x.x" in redacted and "10.20.30.40" not in redacted
    assert "172.16.x.x" in redacted and "172.16.5.9" not in redacted
    assert "[REDACTED_EMAIL]" in redacted and "tester@example.org" not in redacted
    assert "VID_2109&PID_0822" in redacted

    # 2. Full VL822 2-tier SS/SSP cascade test
    root_id = "USB\\ROOT_HUB30\\4&111111&0&0"
    ss_cascade_pnp = [
        {"InstanceId": root_id, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_0822\\5&100&0&1", "Parent": root_id, "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_0822\\6&200&0&4", "Parent": "USB\\VID_2109&PID_0822\\5&100&0&1", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_2822\\5&100&0&2", "Parent": root_id, "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_2822\\6&200&0&5", "Parent": "USB\\VID_2109&PID_2822\\5&100&0&2", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_0BDA&PID_9210\\0123456789AB", "Parent": "USB\\VID_2109&PID_0822\\5&100&0&1", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_1A86&PID_7523\\7&300&0&1", "Parent": "USB\\VID_2109&PID_2822\\6&200&0&5", "Present": True, "Status": "OK"},
    ]
    ss_topo = analyze_vl822_topology(
        ss_cascade_pnp,
        ioctl_hubs=[{"vid": "2109", "pid": "0822", "ports": [{"port": 1, "negotiated_speed": "SSP 10G"}]}],
    )
    assert ss_topo["cascade_detected"] is True
    assert ss_topo["hs_only_fallback"] is False
    assert ss_topo["negotiated_mode"] == "SSP_10G"
    assert not ss_topo["anomalies"]

    # 3. Tier classification check
    t1 = classify_device_tier("USB\\VID_0BDA&PID_9210\\0123456789AB", ss_topo["parent_map"], ss_topo["hub_tiers"])
    t2 = classify_device_tier("USB\\VID_1A86&PID_7523\\7&300&0&1", ss_topo["parent_map"], ss_topo["hub_tiers"])
    assert t1["tier"] == "tier-1" and t1["hub_bus"] == "USB3"
    assert t2["tier"] == "tier-2" and t2["hub_bus"] == "USB2"

    # 4. Missing PID_0822 (HS-only fallback) anomaly detection
    hs_only_pnp = [
        {"InstanceId": root_id, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_2822\\5&100&0&2", "Parent": root_id, "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_2822\\6&200&0&5", "Parent": "USB\\VID_2109&PID_2822\\5&100&0&2", "Present": True, "Status": "OK"},
        {"InstanceId": "USB\\VID_2109&PID_0822\\5&100&0&1", "Parent": root_id, "Present": False, "Status": "Unknown"},
    ]
    hs_topo = analyze_vl822_topology(hs_only_pnp)
    assert hs_topo["hs_only_fallback"] is True
    assert hs_topo["negotiated_mode"] == "HS_ONLY_USB2"
    assert any(a["code"] == "VL822_HS_ONLY_FALLBACK" for a in hs_topo["anomalies"])

    # 5. Descriptor & speed decoding + safe path guard
    hc_ppps = decode_hub_characteristics(0x0089)
    hc_gang = decode_hub_characteristics(0x0000)
    assert hc_ppps["ppps_supported"] is True and hc_gang["power_switching_mode"] == "ganged"
    assert decode_usb_speed(3, 0x05) == "SSP 10G"
    assert decode_usb_speed(2, 0x00) == "HS 480M"

    refused_raw = False
    try:
        validate_safe_path(r"\\.\PhysicalDrive1", allow_readonly=True)
    except ValueError:
        refused_raw = True
    assert refused_raw, "validate_safe_path must reject raw disk path"

    out = {
        "selftest": "pass",
        "partner": PARTNER_NAME,
        "redaction_ok": True,
        "ss_cascade_mode": ss_topo["negotiated_mode"],
        "hs_fallback_detected": hs_topo["hs_only_fallback"],
        "tier_classification_ok": True,
        "safe_path_guard_ok": refused_raw,
    }
    print(json.dumps(out, indent=2))
    return out


def _strip_internal_fields(topo: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in topo.items() if not k.startswith("_") and k != "parent_map"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=f"Non-destructive USB hub benchmark for {PRODUCT_NAME} (VIA Labs VL822)"
    )
    ap.add_argument("--selftest", action="store_true", help="Run offline unit self-tests without hardware")
    ap.add_argument(
        "--mode",
        choices=("all", "topology", "serial", "openbridge", "interdevice", "storage", "onoff", "events"),
        default="all",
        help="Benchmark mode to execute",
    )
    ap.add_argument("--out", default=None, help="Optional JSON output file path")
    ap.add_argument("--redact", action="store_true", help="Redact MAC addresses, private LAN IPs, and emails")
    ap.add_argument(
        "--no-openbridge-discover",
        action="store_true",
        help="Skip 'python -m src.cli --json devices discover' in openbridge/interdevice mode",
    )
    ap.add_argument("--serial-duration", type=float, default=5.0, help="Passive serial capture window (seconds)")
    ap.add_argument(
        "--airgradient-capture-s",
        type=float,
        default=6.0,
        help="AirGradient ONE passive serial telemetry capture window (seconds)",
    )
    ap.add_argument(
        "--crowpanel-pings",
        type=int,
        default=10,
        help="Number of sys.ping RTT samples to run over CrowPanel v5 sealed link",
    )
    ap.add_argument(
        "--crowpanel-no-reset",
        action="store_true",
        help="Do not trigger clean RTS reset on CrowPanel if OB-SER-SYNC is not seen passively",
    )
    ap.add_argument("--storage-path", default=None, help="Optional mounted USB drive/folder for safe storage probe")
    ap.add_argument(
        "--allow-temp-write",
        action="store_true",
        help="Allow isolated temp file SHA-256 test inside <drive>/_ob_kalea_bench (default is strictly read-only)",
    )
    ap.add_argument("--interactive", action="store_true", help="Interactive guided prompt for ON/OFF switch isolation")
    ap.add_argument("--poll-only", action="store_true", help="Non-blocking poll mode for ON/OFF isolation")
    ap.add_argument("--poll-s", type=float, default=15.0, help="Polling duration for ON/OFF isolation (seconds)")
    ap.add_argument("--target-vid", default=None, help="Optional target USB VID (4 hex chars) for ON/OFF isolation")
    ap.add_argument("--target-pid", default=None, help="Optional target USB PID (4 hex chars) for ON/OFF isolation")
    ap.add_argument("--event-minutes", type=int, default=15, help="Lookback window for USB/PnP Event Log query")
    args = ap.parse_args(argv)

    if args.selftest:
        selftest()
        return 0

    report: dict[str, Any] = {
        "meta": {
            "partner": PARTNER_NAME,
            "product": PRODUCT_NAME,
            "mode": args.mode,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "host_platform": platform.platform(),
            "python": sys.version.split()[0],
            "redacted": bool(args.redact),
        }
    }

    topo_raw: dict[str, Any] | None = None
    inv_raw: dict[str, Any] | None = None

    if args.mode in ("all", "topology", "serial", "interdevice", "storage"):
        topo_raw = probe_vl822_topology()
        inv_raw = inventory_downstream_ports(topo_raw)
        report["topology"] = _strip_internal_fields(topo_raw)
        report["downstream_inventory"] = inv_raw

    if args.mode in ("all", "serial"):
        ports = (inv_raw or {}).get("com_ports", [])
        report["serial_retention"] = bench_serial_retention(duration_s=args.serial_duration, ports=ports)

    if args.mode in ("all", "openbridge", "interdevice"):
        report["openbridge_live"] = bench_openbridge_live_through_hub(
            run_discover=not args.no_openbridge_discover
        )

    if args.mode in ("all", "interdevice"):
        report["airgradient_serial"] = bench_airgradient_serial_through_hub(
            inventory=inv_raw,
            capture_s=args.airgradient_capture_s,
        )
        _, panel_devices = _correlate_openbridge_and_hub_devices(
            topology=topo_raw or {},
            inventory=inv_raw or {},
            openbridge_live=report.get("openbridge_live"),
            airgradient_result=report.get("airgradient_serial"),
        )
        routing_holder: dict[str, Any] = {}

        def _route_on_live_panel(panel: Any, info: dict[str, Any]) -> None:
            routing_holder["result"] = _execute_crowpanel_routing(panel, info, panel_devices)

        report["crowpanel_v5"] = bench_crowpanel_v5_through_hub(
            inventory=inv_raw,
            ping_count=args.crowpanel_pings,
            allow_reset=not args.crowpanel_no_reset,
            post_connect_fn=_route_on_live_panel,
        )
        report["interdevice"] = bench_interdevice_through_hub(
            topology=topo_raw,
            inventory=inv_raw,
            openbridge_live=report.get("openbridge_live"),
            airgradient_result=report.get("airgradient_serial"),
            crowpanel_result=report.get("crowpanel_v5"),
            routing_result=routing_holder.get("result"),
            run_discover=not args.no_openbridge_discover,
            allow_reset=not args.crowpanel_no_reset,
        )

    if args.mode in ("all", "storage"):
        report["storage_readonly"] = bench_storage_readonly_through_hub(
            drive_or_path=args.storage_path,
            allow_temp_write=args.allow_temp_write,
        )

    if args.mode == "onoff":
        interactive = bool(args.interactive) and not bool(args.poll_only)
        report["onoff_isolation"] = bench_onoff_isolation(
            target_vid=args.target_vid,
            target_pid=args.target_pid,
            interactive=interactive,
            poll_s=args.poll_s,
        )

    if args.mode in ("all", "events"):
        report["usb_event_log"] = query_usb_event_log(minutes=args.event_minutes)

    final_report = redact_data(report) if args.redact else report
    payload = json.dumps(final_report, indent=2, default=str)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        print(f"Saved {PARTNER_NAME} VL822 benchmark report to {out_path}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
