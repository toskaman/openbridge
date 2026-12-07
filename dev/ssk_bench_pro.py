#!/usr/bin/env python3
"""SSK DK204 dual-bay USB NVMe non-destructive benchmark & USB/SCSI forensics harness (Python 3.14, stdlib + ctypes)."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import multiprocessing as mp
import ntpath
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BENCH_DIR = "_ob_ssk_bench_pro"
SECTOR = 4096
CDI_EXE = Path(r"C:\Program Files\CrystalDiskInfo\DiskInfo64.exe")
CDI_TXT = Path(r"C:\Program Files\CrystalDiskInfo\DiskInfo.txt")

IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x00220448
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x0022045C
USB_HUB_GUID = "{f18a0e88-c30c-11d0-8815-00a0c906bed8}"

GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
FILE_SHARE_RW = 0x00000001 | 0x00000002
CREATE_ALWAYS, OPEN_EXISTING = 2, 3
FLAG_ASYNC_UNBUFFERED = 0x40000000 | 0x20000000 | 0x80000000  # OVERLAPPED|NO_BUFFERING|WRITE_THROUGH
FLAG_UNBUFFERED = 0x20000000 | 0x80000000
MEM_COMMIT_RESERVE, PAGE_READWRITE, MEM_RELEASE = 0x3000, 0x04, 0x8000
ERROR_IO_PENDING = 997
INVALID_HANDLE = ctypes.c_void_p(-1).value
BUS_TYPES = {0: "Unknown", 1: "SCSI", 3: "ATA", 7: "USB", 8: "RAID", 10: "SAS", 11: "SATA", 17: "NVMe"}
USB_SPEEDS = {0: "LowSpeed (1.5M)", 1: "FullSpeed (12M)", 2: "HighSpeed (480M)", 3: "SuperSpeed (5G+)"}
_SAFE_RE = re.compile(rf"^[A-Za-z]:\\{BENCH_DIR}(\\.+)?$", re.IGNORECASE)


# ── Safety & Path Guards ─────────────────────────────────────────────────────
def norm_drive(drive: str) -> str:
    d = drive.strip().rstrip("\\/").upper()
    if len(d) == 1 and d.isalpha():
        d += ":"
    if not (len(d) == 2 and d[0].isalpha() and d[1] == ":"):
        raise ValueError(f"Invalid drive letter: {drive!r}")
    return d


def validate_safe_path(path_str: str) -> str:
    norm = ntpath.normpath(path_str.replace("/", "\\"))
    if norm.startswith("\\\\") or not _SAFE_RE.match(norm):
        raise ValueError(f"Unsafe path blocked (must be inside <DRIVE>:\\{BENCH_DIR}\\): {path_str!r}")
    return norm


def bench_dir_for(drive: str) -> Path:
    return Path(validate_safe_path(f"{norm_drive(drive)}\\{BENCH_DIR}"))


def bench_file_for(drive: str, name: str) -> Path:
    if any(c in name for c in ("\\", "/", "..", ":")):
        raise ValueError(f"Invalid bench filename: {name!r}")
    return Path(validate_safe_path(f"{norm_drive(drive)}\\{BENCH_DIR}\\{name}"))


def check_free_space(drive: str, required_bytes: int) -> None:
    root = f"{norm_drive(drive)}\\"
    free = shutil.disk_usage(root).free
    need = int(required_bytes * 1.25)
    if free < need:
        raise RuntimeError(f"Insufficient free space on {root}: free={free // (1<<20)} MiB < required*1.25={need // (1<<20)} MiB")


def cleanup_bench_dir(drive: str) -> None:
    p = bench_dir_for(drive)
    validate_safe_path(str(p))
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


# ── Win32 ctypes Layer ───────────────────────────────────────────────────────
class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


_K32 = None


def k32() -> Any:
    global _K32
    if _K32 is not None:
        return _K32
    if sys.platform != "win32":
        raise RuntimeError("Win32 API requires Windows")
    lib = ctypes.WinDLL("kernel32", use_last_error=True)
    c_vp, dw, hdl = ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE
    lib.CreateFileW.argtypes = [wintypes.LPCWSTR, dw, dw, c_vp, dw, dw, hdl]
    lib.CreateFileW.restype = hdl
    lib.CloseHandle.argtypes, lib.CloseHandle.restype = [hdl], wintypes.BOOL
    lib.DeviceIoControl.argtypes = [hdl, dw, c_vp, dw, c_vp, dw, ctypes.POINTER(dw), c_vp]
    lib.DeviceIoControl.restype = wintypes.BOOL
    lib.VirtualAlloc.argtypes, lib.VirtualAlloc.restype = [c_vp, ctypes.c_size_t, dw, dw], c_vp
    lib.VirtualFree.argtypes, lib.VirtualFree.restype = [c_vp, ctypes.c_size_t, dw], wintypes.BOOL
    lib.CreateEventW.argtypes = [c_vp, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    lib.CreateEventW.restype = hdl
    lib.ResetEvent.argtypes, lib.ResetEvent.restype = [hdl], wintypes.BOOL
    lib.ReadFile.argtypes = [hdl, c_vp, dw, ctypes.POINTER(dw), c_vp]
    lib.ReadFile.restype = wintypes.BOOL
    lib.WriteFile.argtypes = [hdl, c_vp, dw, ctypes.POINTER(dw), c_vp]
    lib.WriteFile.restype = wintypes.BOOL
    lib.WaitForMultipleObjects.argtypes = [dw, ctypes.POINTER(hdl), wintypes.BOOL, dw]
    lib.WaitForMultipleObjects.restype = dw
    lib.GetOverlappedResult.argtypes = [hdl, c_vp, ctypes.POINTER(dw), wintypes.BOOL]
    lib.GetOverlappedResult.restype = wintypes.BOOL
    lib.FlushFileBuffers.argtypes, lib.FlushFileBuffers.restype = [hdl], wintypes.BOOL
    lib.SetFilePointerEx.argtypes = [hdl, ctypes.c_longlong, ctypes.POINTER(ctypes.c_longlong), dw]
    lib.SetFilePointerEx.restype = wintypes.BOOL
    lib.SetEndOfFile.argtypes, lib.SetEndOfFile.restype = [hdl], wintypes.BOOL
    lib.CancelIoEx.argtypes, lib.CancelIoEx.restype = [hdl, c_vp], wintypes.BOOL
    _K32 = lib
    return lib


def run_ps(script: str, timeout: int = 30) -> str:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=timeout, check=False,
    )
    return res.stdout.strip()


def run_ps_json(script: str, timeout: int = 30) -> Any:
    out = run_ps(script, timeout=timeout)
    return json.loads(out) if out else None


# ── 1. USB / SCSI Forensics ──────────────────────────────────────────────────
def _cstr(buf: bytes, off: int) -> str:
    if off <= 0 or off >= len(buf):
        return ""
    end = buf.find(b"\x00", off)
    return buf[off : (end if end != -1 else len(buf))].decode("ascii", errors="replace").strip()


def parse_storage_device_id_descriptor(buf: bytes) -> list[dict[str, Any]]:
    if len(buf) < 12:
        return []
    _ver, _size, num_ids = struct.unpack_from("<3I", buf, 0)
    pos, out = 12, []
    for _ in range(num_ids):
        if pos + 16 > len(buf):
            break
        codeset, id_type, id_size, next_off, assoc = struct.unpack_from("<IIHHI", buf, pos)
        raw_id = buf[pos + 16 : pos + 16 + id_size]
        out.append({
            "codeset": codeset,
            "type": id_type,
            "assoc": assoc,
            "hex": raw_id.hex(),
            "ascii": "".join(chr(b) for b in raw_id if 32 <= b < 127).strip(),
        })
        if next_off <= 0:
            break
        pos += next_off
    return out


def decode_usb_v2_flags(flags: int) -> dict[str, Any]:
    ss_op, ss_cap = bool(flags & 0x1), bool(flags & 0x2)
    ssp_op, ssp_cap = bool(flags & 0x4), bool(flags & 0x8)
    speed = "SuperSpeedPlus (10 Gbps)" if ssp_op else ("SuperSpeed (5 Gbps)" if ss_op else "USB 2.0 or lower")
    return {
        "flags_hex": f"0x{flags:x}",
        "superspeed_operating": ss_op,
        "superspeed_capable": ss_cap,
        "superspeedplus_operating": ssp_op,
        "superspeedplus_capable": ssp_cap,
        "link_speed": speed,
    }


def _ioctl_storage_prop(handle: int, prop_id: int, buf_size: int = 4096) -> bytes | None:
    q = struct.pack("<III", prop_id, 0, 0)  # PropertyId, PropertyStandardQuery(0), 4 pad bytes
    out = ctypes.create_string_buffer(buf_size)
    ret = wintypes.DWORD(0)
    ok = k32().DeviceIoControl(handle, IOCTL_STORAGE_QUERY_PROPERTY, q, len(q), out, buf_size, ctypes.byref(ret), None)
    return out.raw[: ret.value] if ok and ret.value > 0 else None


def query_storage_properties(disk_num: int) -> dict[str, Any]:
    path = rf"\\.\PhysicalDrive{disk_num}"
    h = k32().CreateFileW(path, 0, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
    if h == INVALID_HANDLE or not h:
        return {"error": f"CreateFileW failed err={ctypes.get_last_error()}"}
    info: dict[str, Any] = {"device_path": path}
    try:
        raw0 = _ioctl_storage_prop(h, 0)
        if raw0 and len(raw0) >= 32:
            v_off, p_off, r_off, s_off = struct.unpack_from("<4I", raw0, 12)
            bus = struct.unpack_from("<I", raw0, 28)[0]
            info["device_property"] = {
                "BusType": BUS_TYPES.get(bus, f"Bus({bus})"),
                "BusTypeRaw": bus,
                "CommandQueueing": bool(raw0[11]),
                "VendorId": _cstr(raw0, v_off),
                "ProductId": _cstr(raw0, p_off),
                "ProductRevision": _cstr(raw0, r_off),
                "SerialNumber": _cstr(raw0, s_off),
            }
        raw3 = _ioctl_storage_prop(h, 3)
        if raw3 and len(raw3) >= 20:
            ver, size, sdi_off, sd_off, dl_off = struct.unpack_from("<5I", raw3, 0)
            ids = parse_storage_device_id_descriptor(raw3[sdi_off:]) if 0 < sdi_off < len(raw3) else []
            info["unique_id_property"] = {
                "Version": ver, "Size": size, "StorageDeviceIdOffset": sdi_off,
                "StorageDeviceOffset": sd_off, "DriveLayoutSignatureOffset": dl_off,
                "vpd83_identifiers": ids,
            }
        raw6 = _ioctl_storage_prop(h, 6)
        if raw6 and len(raw6) >= 28:
            _, _, cl, cl_off, log_s, phys_s, sec_off = struct.unpack_from("<7I", raw6, 0)
            info["alignment_property"] = {
                "BytesPerCacheLine": cl, "BytesOffsetForCacheAlignment": cl_off,
                "BytesPerLogicalSector": log_s, "BytesPerPhysicalSector": phys_s,
                "BytesOffsetForSectorAlignment": sec_off,
            }
        raw8 = _ioctl_storage_prop(h, 8)
        if raw8 and len(raw8) >= 9:
            info["trim_property"] = {"TrimEnabled": bool(raw8[8])}
    finally:
        k32().CloseHandle(h)
    return info


def query_usb_hub_speeds() -> dict[str, Any]:
    D = chr(36)
    ps = "\n".join([
        f"{D}devs = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object {{ {D}_.InstanceId -like 'USB\\VID_0BDA&PID_9210*' }}",
        f"{D}res = @()",
        f"foreach ({D}d in {D}devs) {{",
        f"  {D}parent = (Get-PnpDeviceProperty -InstanceId {D}d.InstanceId -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data",
        f"  {D}loc = (Get-PnpDeviceProperty -InstanceId {D}d.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo' -ErrorAction SilentlyContinue).Data",
        f"  {D}cur = {D}parent; {D}xhci = {D}null",
        f"  for ({D}i=0; {D}i -lt 8 -and {D}cur; {D}i++) {{",
        f"    if ({D}cur -like 'PCI*') {{",
        f"      {D}p = Get-PnpDevice -InstanceId {D}cur -ErrorAction SilentlyContinue",
        f"      {D}xhci = @{{ InstanceId = {D}cur; FriendlyName = {D}p.FriendlyName }}; break",
        "    }",
        f"    {D}cur = (Get-PnpDeviceProperty -InstanceId {D}cur -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data",
        "  }",
        f"  {D}res += @{{ InstanceId = {D}d.InstanceId; FriendlyName = {D}d.FriendlyName; Parent = {D}parent; LocationInfo = {D}loc; Xhci = {D}xhci }}",
        "}",
        f"{D}res | ConvertTo-Json -Depth 4 -Compress",
    ])
    raw_devs = run_ps_json(ps) or []
    if isinstance(raw_devs, dict):
        raw_devs = [raw_devs]
    hubs: dict[str, list[int]] = {}
    for d in raw_devs:
        parent = d.get("Parent")
        m = re.search(r"Port_#(\d+)", str(d.get("LocationInfo") or ""))
        if parent:
            hubs.setdefault(parent, [])
            if m:
                hubs[parent].append(int(m.group(1)))

    hub_reports: list[dict[str, Any]] = []
    for parent_id, hinted_ports in hubs.items():
        dev_path = f"\\\\?\\{parent_id.replace(chr(92), '#')}#{USB_HUB_GUID}"
        h = k32().CreateFileW(dev_path, GENERIC_WRITE, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
        if h == INVALID_HANDLE or not h:
            h = k32().CreateFileW(dev_path, 0, FILE_SHARE_RW, None, OPEN_EXISTING, 0, None)
        if h == INVALID_HANDLE or not h:
            hub_reports.append({"hub": parent_id, "error": f"Open hub failed err={ctypes.get_last_error()}"})
            continue
        ports_out: list[dict[str, Any]] = []
        try:
            scan_ports = sorted(set(hinted_ports) | set(range(1, 17)))
            for port in scan_ports:
                buf = bytearray(512)
                struct.pack_into("<I", buf, 0, port)
                c_buf = (ctypes.c_char * len(buf)).from_buffer(buf)
                ret = wintypes.DWORD(0)
                ok = k32().DeviceIoControl(
                    h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, c_buf, len(buf), c_buf, len(buf), ctypes.byref(ret), None
                )
                if not ok or ret.value < 35:
                    continue
                conn_status = struct.unpack_from("<I", buf, 31)[0]
                if conn_status != 1 and port not in hinted_ports:
                    continue
                vid, pid, bcd_dev = struct.unpack_from("<HHH", buf, 12)
                bcd_usb = struct.unpack_from("<H", buf, 6)[0]
                speed_b = buf[23]
                v2_in = bytearray(struct.pack("<4I", port, 16, 7, 0))  # SupportedUsbProtocols=7 required!
                c_v2 = (ctypes.c_char * 16).from_buffer(v2_in)
                ret2 = wintypes.DWORD(0)
                ok2 = k32().DeviceIoControl(
                    h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, c_v2, 16, c_v2, 16, ctypes.byref(ret2), None
                )
                v2_info: dict[str, Any]
                if ok2 and ret2.value >= 16:
                    _, _, sup_proto, flags = struct.unpack_from("<4I", v2_in, 0)
                    v2_info = {"supported_protocols_mask": sup_proto, **decode_usb_v2_flags(flags)}
                else:
                    v2_info = {"error": f"V2 IOCTL failed err={ctypes.get_last_error()}"}
                ports_out.append({
                    "port": port, "connected": conn_status == 1,
                    "vid": f"0x{vid:04X}", "pid": f"0x{pid:04X}",
                    "bcdUSB": f"{bcd_usb >> 8}.{(bcd_usb >> 4) & 0xF}{bcd_usb & 0xF}",
                    "bcdDevice": f"0x{bcd_dev:04X}",
                    "ex_speed": USB_SPEEDS.get(speed_b, f"Unknown({speed_b})"),
                    "v2": v2_info,
                })
        finally:
            k32().CloseHandle(h)
        hub_reports.append({"hub": parent_id, "device_path": dev_path, "ports": ports_out})

    fsutil = subprocess.run(["fsutil", "behavior", "query", "DisableDeleteNotify"], capture_output=True, text=True, check=False)
    return {"rtl9210_devices": raw_devs, "hubs": hub_reports, "fsutil_disable_delete_notify": fsutil.stdout.strip()}


def collect_forensics(drives: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"drives": {}, "usb_topology": {}}
    vpd_sets: dict[str, list[str]] = {}
    for drv in drives:
        d = norm_drive(drv)
        letter = d[0]
        D = chr(36)
        ps = "\n".join([
            f"{D}disk = Get-Partition -DriveLetter '{letter}' -ErrorAction Stop | Get-Disk",
            f"{D}pd = Get-PhysicalDisk | Where-Object {{ {D}_.DeviceId -eq [string]{D}disk.Number }} | Select-Object -First 1",
            f"{D}rel = if ({D}pd) {{ {D}pd | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue }} else {{ {D}null }}",
            "@{",
            f"  DiskNumber = {D}disk.Number; FriendlyName = {D}disk.FriendlyName; SerialNumber = {D}disk.SerialNumber",
            f"  BusType = [string]{D}disk.BusType; Size = {D}disk.Size; PartitionStyle = [string]{D}disk.PartitionStyle",
            f"  PhysicalSectorSize = {D}disk.PhysicalSectorSize; LogicalSectorSize = {D}disk.LogicalSectorSize; UniqueId = {D}disk.UniqueId",
            f"  MediaType = if ({D}pd) {{ [string]{D}pd.MediaType }} else {{ {D}null }}",
            f"  HealthStatus = if ({D}pd) {{ [string]{D}pd.HealthStatus }} else {{ {D}null }}",
            f"  Reliability = if ({D}rel) {{ @{{ Temperature = {D}rel.Temperature; Wear = {D}rel.Wear; ReadErrorsTotal = {D}rel.ReadErrorsTotal; WriteErrorsTotal = {D}rel.WriteErrorsTotal; PowerOnHours = {D}rel.PowerOnHours }} }} else {{ {D}null }}",
            "} | ConvertTo-Json -Depth 4 -Compress",
        ])
        wmi = run_ps_json(ps) or {}
        disk_num = wmi.get("DiskNumber")
        ioctl = query_storage_properties(int(disk_num)) if disk_num is not None else {"error": "DiskNumber unresolved"}
        vpd = ioctl.get("unique_id_property", {}).get("vpd83_identifiers", [])
        vpd_sets[d] = [f"{x['type']}:{x['hex']}" for x in vpd]
        out["drives"][d] = {"disk_info": wmi, "ioctl": ioctl}
    if len(drives) >= 2:
        d0, d1 = norm_drive(drives[0]), norm_drive(drives[1])
        shared = sorted(set(vpd_sets.get(d0, [])) & set(vpd_sets.get(d1, [])))
        out["vpd83_cross_bay_collision"] = {"identical_entries": shared, "collision_detected": bool(shared)}
    out["usb_topology"] = query_usb_hub_speeds()
    return out


# ── 2. CrystalDiskInfo SMART & Telemetry ─────────────────────────────────────
def parse_cdi_text(text: str, drives: list[str] | None = None) -> dict[str, dict[str, Any]]:
    wanted = {norm_drive(d) for d in drives} if drives else None
    blocks = re.split(r"(?m)^-{40,}\r?\n\s*\(\d+\)\s+[^\r\n]+\r?\n-{40,}\r?\n", text)
    parsed: dict[str, dict[str, Any]] = {}
    for blk in blocks[1:]:
        kv: dict[str, str] = {}
        smart_rows: dict[str, int] = {}
        smart_by_id: dict[str, int] = {}
        in_smart = False
        for line in blk.splitlines():
            s = line.strip()
            if s.startswith("-- S.M.A.R.T."):
                in_smart = True
                continue
            if s.startswith("-- "):
                in_smart = False
                continue
            if not in_smart:
                m = re.match(r"^\s*([^:]+?)\s*:\s*(.+?)\s*$", line)
                if m:
                    kv[m.group(1).strip()] = m.group(2).strip()
            else:
                ms = re.match(r"^([0-9A-Fa-f]{2})\s+([0-9A-Fa-f]{12})\s+(.+?)\s*$", s)
                if ms:
                    raw_val = int(ms.group(2), 16)
                    smart_by_id[ms.group(1).upper()] = raw_val
                    smart_rows[ms.group(3).strip().lower()] = raw_val

        letters = [f"{m.upper()}:" for m in re.findall(r"([A-Za-z]):", kv.get("Drive Letter", ""))]
        if wanted and not (wanted & set(letters)):
            continue
        key = next((l for l in letters if not wanted or l in wanted), kv.get("Model", "UNKNOWN"))

        def _first_int(val: str | None) -> int | None:
            m = re.search(r"(-?\d+)", val or "")
            return int(m.group(1)) if m else None

        def _smart_lookup(attr_id: str | None = None, *needles: str) -> int | None:
            if attr_id is not None and attr_id.upper() in smart_by_id:
                return smart_by_id[attr_id.upper()]
            for k, v in smart_rows.items():
                if any(n in k for n in needles):
                    return v
            return None

        temp_c = _first_int(kv.get("Temperature"))
        if temp_c is None:
            raw_s1 = _smart_lookup("12", "temperature sensor 1")
            if raw_s1 is not None and raw_s1 > 0:
                temp_c = raw_s1 - 273 if raw_s1 > 200 else raw_s1
        s2_c = _first_int(kv.get("Temperature 2") or kv.get("(Temperature 2)"))
        if s2_c is None:
            raw_s2 = _smart_lookup("13", "temperature sensor 2")
            if raw_s2 is not None and raw_s2 > 0:
                s2_c = raw_s2 - 273 if raw_s2 > 200 else raw_s2
        hs_raw = kv.get("Health Status", "")
        hs_pct = _first_int(re.search(r"\((\d+)\s*\%\)", hs_raw).group(1)) if re.search(r"\((\d+)\s*\%\)", hs_raw) else None
        power_on_hours = _first_int(kv.get("Power On Hours"))
        if power_on_hours is None:
            power_on_hours = _smart_lookup("0C", "power on hours")
        power_on_count = _first_int(kv.get("Power On Count"))
        if power_on_count is None:
            power_on_count = _smart_lookup("0B", "power on count")

        parsed[key] = {
            "model": kv.get("Model", ""),
            "serial": kv.get("Serial Number", ""),
            "firmware": kv.get("Firmware", ""),
            "features": kv.get("Features", ""),
            "drive_letter": " ".join(letters),
            "temperature_c": temp_c,
            "sensor2_c": s2_c,
            "health_status": hs_raw.split("(")[0].strip() if hs_raw else "",
            "health_pct": hs_pct,
            "power_on_hours": power_on_hours,
            "power_on_count": power_on_count,
            "host_reads": _first_int(kv.get("Host Reads")),
            "host_writes": _first_int(kv.get("Host Writes")),
            "critical_warning": _smart_lookup("01", "critical warning"),
            "pct_used": _smart_lookup("05", "percentage used"),
            "data_units_read": _smart_lookup("06", "data units read"),
            "data_units_written": _smart_lookup("07", "data units written"),
            "host_read_cmds": _smart_lookup("08", "host read commands"),
            "host_write_cmds": _smart_lookup("09", "host write commands"),
            "controller_busy_time_min": _smart_lookup("0A", "controller busy time"),
            "unsafe_shutdowns": _smart_lookup("0D", "unsafe shutdowns"),
            "media_errors": _smart_lookup("0E", "media and data integrity errors"),
            "error_log_entries": _smart_lookup("0F", "error information log entries"),
            "warning_temp_time_min": _smart_lookup("10", "warning composite temperature time"),
            "critical_temp_time_min": _smart_lookup("11", "critical composite temperature time"),
        }
    return parsed


def sample_cdi_smart(drives: list[str]) -> dict[str, Any]:
    if not CDI_EXE.exists():
        return {"available": False, "drives": {}}
    try:
        subprocess.run([str(CDI_EXE), "/CopyExit"], timeout=25, check=False, capture_output=True)
        if not CDI_TXT.exists():
            return {"available": True, "error": "DiskInfo.txt not generated", "drives": {}}
        raw = CDI_TXT.read_bytes()
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig", errors="replace")
        return {"available": True, "drives": parse_cdi_text(text, drives)}
    except Exception as exc:
        return {"available": True, "error": str(exc), "drives": {}}
    finally:
        try:
            CDI_TXT.unlink(missing_ok=True)
        except OSError:
            pass


def compute_smart_delta(pre: dict[str, Any], post: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pre_d, post_d = pre.get("drives", pre), post.get("drives", post)
    num_fields = (
        "temperature_c", "sensor2_c", "health_pct", "power_on_hours", "power_on_count",
        "host_reads", "host_writes", "critical_warning", "pct_used",
        "data_units_read", "data_units_written", "host_read_cmds", "host_write_cmds",
        "controller_busy_time_min", "unsafe_shutdowns", "media_errors",
        "error_log_entries", "warning_temp_time_min", "critical_temp_time_min",
    )
    out: dict[str, dict[str, Any]] = {}
    for drv in sorted(set(pre_d) | set(post_d)):
        a, b = pre_d.get(drv, {}), post_d.get(drv, {})
        d: dict[str, Any] = {}
        for f in num_fields:
            va, vb = a.get(f), b.get(f)
            d[f] = (vb - va) if isinstance(va, (int, float)) and isinstance(vb, (int, float)) else None
        out[drv] = d
    return out


# ── 3. True Win32 Overlapped Async I/O Benchmark Matrix ──────────────────────
def calc_stats(lat_ms: list[float]) -> dict[str, Any]:
    n = len(lat_ms)
    if n == 0:
        return {k: 0.0 for k in ("min_ms", "p50_ms", "p90_ms", "p95_ms", "p99_ms", "p999_ms", "max_ms")} | {"count": 0}
    s = sorted(lat_ms)

    def pct(p: float) -> float:
        idx = min(n - 1, max(0, int((p / 100.0) * (n - 1) + 0.5)))
        return round(s[idx], 3)

    return {
        "count": n, "min_ms": round(s[0], 3), "p50_ms": pct(50), "p90_ms": pct(90),
        "p95_ms": pct(95), "p99_ms": pct(99), "p999_ms": pct(99.9), "max_ms": round(s[-1], 3),
    }


def _alloc_aligned(size: int) -> int:
    ptr = k32().VirtualAlloc(None, size, MEM_COMMIT_RESERVE, PAGE_READWRITE)
    if not ptr:
        raise MemoryError(f"VirtualAlloc({size}) failed err={ctypes.get_last_error()}")
    return int(ptr)


def run_async_io(
    path: Path, mode: str, block_size: int, qd: int, ops: list[tuple[str, int]], create: bool = False, prealloc_bytes: int = 0
) -> dict[str, Any]:
    validate_safe_path(str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    lib = k32()
    disp = CREATE_ALWAYS if create else OPEN_EXISTING
    h = lib.CreateFileW(str(path), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_RW, None, disp, FLAG_ASYNC_UNBUFFERED, None)
    if h == INVALID_HANDLE or not h:
        raise OSError(f"CreateFileW({path}) failed err={ctypes.get_last_error()}")

    bufs: list[int] = []
    events: list[int] = []
    try:
        if create and prealloc_bytes > 0:
            if not lib.SetFilePointerEx(h, prealloc_bytes, None, 0) or not lib.SetEndOfFile(h):
                raise OSError(f"Prealloc failed err={ctypes.get_last_error()}")
        rng = random.Random(0x55AA204)
        pattern = rng.randbytes(block_size)
        for _ in range(qd):
            ptr = _alloc_aligned(block_size)
            ctypes.memmove(ptr, pattern, block_size)
            bufs.append(ptr)
            ev = lib.CreateEventW(None, True, False, None)
            if not ev:
                raise OSError(f"CreateEventW failed err={ctypes.get_last_error()}")
            events.append(ev)

        ovs = [OVERLAPPED() for _ in range(qd)]
        t0_slot = [0] * qd
        op_kind_slot = [""] * qd
        in_flight: list[int] = []
        r_lat, w_lat = [], []
        bytes_done, next_idx = 0, 0
        xfer = wintypes.DWORD(0)

        def submit(slot: int) -> bool:
            nonlocal next_idx, bytes_done
            while next_idx < len(ops):
                kind, off = ops[next_idx]
                next_idx += 1
                lib.ResetEvent(events[slot])
                ov = ovs[slot]
                ov.Offset, ov.OffsetHigh, ov.hEvent = off & 0xFFFFFFFF, (off >> 32) & 0xFFFFFFFF, events[slot]
                t0 = time.perf_counter_ns()
                t0_slot[slot], op_kind_slot[slot] = t0, kind
                fn = lib.WriteFile if kind == "w" else lib.ReadFile
                ok = fn(h, bufs[slot], block_size, ctypes.byref(xfer), ctypes.byref(ov))
                if ok:
                    if not lib.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(xfer), True):
                        raise OSError(f"GetOverlappedResult sync failed err={ctypes.get_last_error()}")
                    dt_ms = (time.perf_counter_ns() - t0) / 1e6
                    (w_lat if kind == "w" else r_lat).append(dt_ms)
                    bytes_done += xfer.value
                    continue
                err = ctypes.get_last_error()
                if err == ERROR_IO_PENDING:
                    in_flight.append(slot)
                    return True
                raise OSError(f"Async {kind} failed at off={off} err={err}")
            return False

        wall0 = time.perf_counter()
        for s in range(min(qd, len(ops))):
            submit(s)
        while in_flight:
            arr = (wintypes.HANDLE * len(in_flight))(*[events[s] for s in in_flight])
            w = lib.WaitForMultipleObjects(len(in_flight), arr, False, 60000)
            if w >= len(in_flight):
                raise TimeoutError(f"WaitForMultipleObjects returned 0x{w:x} err={ctypes.get_last_error()}")
            slot = in_flight.pop(w)
            if not lib.GetOverlappedResult(h, ctypes.byref(ovs[slot]), ctypes.byref(xfer), True):
                raise OSError(f"GetOverlappedResult failed err={ctypes.get_last_error()}")
            dt_ms = (time.perf_counter_ns() - t0_slot[slot]) / 1e6
            (w_lat if op_kind_slot[slot] == "w" else r_lat).append(dt_ms)
            bytes_done += xfer.value
            submit(slot)
        if mode in ("w", "mixed"):
            lib.FlushFileBuffers(h)
        wall_s = max(time.perf_counter() - wall0, 1e-9)
    finally:
        lib.CancelIoEx(h, None)
        lib.CloseHandle(h)
        for ev in events:
            lib.CloseHandle(ev)
        for ptr in bufs:
            lib.VirtualFree(ptr, 0, MEM_RELEASE)

    all_lat = r_lat + w_lat
    res: dict[str, Any] = {
        "bytes": bytes_done, "ops": len(all_lat), "wall_s": round(wall_s, 4),
        "mib_s": round((bytes_done / (1 << 20)) / wall_s, 2),
        "iops": round(len(all_lat) / wall_s, 1),
        "lat": calc_stats(all_lat),
    }
    if mode == "mixed":
        res.update({
            "total_iops": round(len(all_lat) / wall_s, 1),
            "read_iops": round(len(r_lat) / wall_s, 1),
            "write_iops": round(len(w_lat) / wall_s, 1),
            "read_lat": calc_stats(r_lat),
            "write_lat": calc_stats(w_lat),
        })
    return res


def _make_seq_ops(kind: str, total_mib: int, blk: int) -> list[tuple[str, int]]:
    return [(kind, i * blk) for i in range((total_mib * (1 << 20)) // blk)]


def _make_rand_ops(kind: str, region_mib: int, count: int, seed: int) -> list[tuple[str, int]]:
    rng = random.Random(seed)
    n_blks = (region_mib * (1 << 20)) // SECTOR
    if kind == "mixed":
        return [("r" if rng.random() < 0.70 else "w", rng.randrange(n_blks) * SECTOR) for _ in range(count)]
    return [(kind, rng.randrange(n_blks) * SECTOR) for _ in range(count)]


def run_single_bay_matrix(drive: str, cfg: dict[str, int]) -> dict[str, Any]:
    seq_b, rand_b = cfg["seq_mib"] * (1 << 20), cfg["rand_mib"] * (1 << 20)
    check_free_space(drive, max(seq_b, rand_b))
    f_seq = bench_file_for(drive, "seq_test.bin")
    f_rnd = bench_file_for(drive, "rand_test.bin")
    try:
        seq_1m_w = run_async_io(f_seq, "w", 1 << 20, 8, _make_seq_ops("w", cfg["seq_mib"], 1 << 20), create=True, prealloc_bytes=seq_b)
        seq_1m_r = run_async_io(f_seq, "r", 1 << 20, 8, _make_seq_ops("r", cfg["seq_mib"], 1 << 20))
        seq_128_w = run_async_io(f_seq, "w", 128 << 10, 32, _make_seq_ops("w", cfg["seq_mib"], 128 << 10), create=True, prealloc_bytes=seq_b)
        seq_128_r = run_async_io(f_seq, "r", 128 << 10, 32, _make_seq_ops("r", cfg["seq_mib"], 128 << 10))
        f_seq.unlink(missing_ok=True)

        # Pre-fill random region sequentially so VDL == rand_b
        run_async_io(f_rnd, "w", 1 << 20, 8, _make_seq_ops("w", cfg["rand_mib"], 1 << 20), create=True, prealloc_bytes=rand_b)
        r4_q1_r = run_async_io(f_rnd, "r", SECTOR, 1, _make_rand_ops("r", cfg["rand_mib"], cfg["rand_q1_ops"], 101))
        r4_q1_w = run_async_io(f_rnd, "w", SECTOR, 1, _make_rand_ops("w", cfg["rand_mib"], cfg["rand_q1_ops"], 102))
        r4_q32_r = run_async_io(f_rnd, "r", SECTOR, 32, _make_rand_ops("r", cfg["rand_mib"], cfg["rand_q32_ops"], 201))
        r4_q32_w = run_async_io(f_rnd, "w", SECTOR, 32, _make_rand_ops("w", cfg["rand_mib"], cfg["rand_q32_ops"], 202))
        mixed = run_async_io(f_rnd, "mixed", SECTOR, 8, _make_rand_ops("mixed", cfg["rand_mib"], cfg["mixed_ops"], 303))
        return {
            "seq_1m_q8": {"write": seq_1m_w, "read": seq_1m_r},
            "seq_128k_q32": {"write": seq_128_w, "read": seq_128_r},
            "rand_4k_q1": {"read": r4_q1_r, "write": r4_q1_w},
            "rand_4k_q32": {"read": r4_q32_r, "write": r4_q32_w},
            "mixed_70r_30w_4k_q8": mixed,
        }
    finally:
        cleanup_bench_dir(drive)


def _dual_bench_worker(drive: str, bay_idx: int, cfg: dict[str, int], barrier: Any, out_q: Any) -> None:
    try:
        seq_b, rand_b = cfg["seq_mib"] * (1 << 20), cfg["rand_mib"] * (1 << 20)
        check_free_space(drive, max(seq_b, rand_b))
        f_seq, f_rnd = bench_file_for(drive, "dual_seq.bin"), bench_file_for(drive, "dual_rnd.bin")
        res: dict[str, Any] = {}
        barrier.wait(timeout=60)
        res["seq_1m_q8_write"] = run_async_io(f_seq, "w", 1 << 20, 8, _make_seq_ops("w", cfg["seq_mib"], 1 << 20), create=True, prealloc_bytes=seq_b)
        barrier.wait(timeout=180)
        res["seq_1m_q8_read"] = run_async_io(f_seq, "r", 1 << 20, 8, _make_seq_ops("r", cfg["seq_mib"], 1 << 20))
        f_seq.unlink(missing_ok=True)
        run_async_io(f_rnd, "w", 1 << 20, 8, _make_seq_ops("w", cfg["rand_mib"], 1 << 20), create=True, prealloc_bytes=rand_b)
        barrier.wait(timeout=180)
        res["rand_4k_q32_read"] = run_async_io(f_rnd, "r", SECTOR, 32, _make_rand_ops("r", cfg["rand_mib"], cfg["rand_q32_ops"], 401 + bay_idx))
        barrier.wait(timeout=180)
        res["rand_4k_q32_write"] = run_async_io(f_rnd, "w", SECTOR, 32, _make_rand_ops("w", cfg["rand_mib"], cfg["rand_q32_ops"], 501 + bay_idx))
        out_q.put((drive, res, None))
    except Exception as exc:
        out_q.put((drive, None, str(exc)))
    finally:
        cleanup_bench_dir(drive)


def run_dual_bay_matrix(drives: list[str], cfg: dict[str, int]) -> dict[str, Any]:
    barrier, out_q = mp.Barrier(2), mp.Queue()
    procs = [mp.Process(target=_dual_bench_worker, args=(drives[i], i, cfg, barrier, out_q)) for i in range(2)]
    for p in procs:
        p.start()
    results = {}
    for _ in range(2):
        drv, data, err = out_q.get()
        if err:
            for p in procs:
                p.terminate()
            raise RuntimeError(f"Dual-bay worker failed on {drv}: {err}")
        results[drv] = data
    for p in procs:
        p.join()

    agg: dict[str, Any] = {}
    for key in ("seq_1m_q8_write", "seq_1m_q8_read", "rand_4k_q32_read", "rand_4k_q32_write"):
        d0, d1 = results[drives[0]][key], results[drives[1]][key]
        wall_s = max(d0["wall_s"], d1["wall_s"])
        tot_bytes, tot_ops = d0["bytes"] + d1["bytes"], d0["ops"] + d1["ops"]
        agg[key] = {
            "per_bay": {drives[0]: d0, drives[1]: d1},
            "wall_s": round(wall_s, 4),
            "agg_mib_s": round((tot_bytes / (1 << 20)) / wall_s, 2),
            "agg_iops": round(tot_ops / wall_s, 1),
        }
    return agg


# ── 4. Concurrent Dual-Bay Data Integrity & Cross-LUN Isolation ──────────────
def build_xorshift64_pool(seed: int, size_bytes: int = 1 << 20) -> bytes:
    x = seed & 0xFFFFFFFFFFFFFFFF or 0x9E3779B97F4A7C15
    n_u64 = (size_bytes + 7) // 8
    out = bytearray(n_u64 * 8)
    for i in range(n_u64):
        x ^= (x << 13) & 0xFFFFFFFFFFFFFFFF
        x ^= x >> 7
        x ^= (x << 17) & 0xFFFFFFFFFFFFFFFF
        struct.pack_into("<Q", out, i * 8, x)
    return bytes(out[:size_bytes])


def build_integrity_chunk(bay_tag: bytes, start_blk: int, n_blks: int, pool: bytes, bay_seed: int) -> bytearray:
    buf = bytearray(n_blks * SECTOR)
    mv_pool = memoryview(pool)
    span = len(pool) - (SECTOR - 16)
    for i in range(n_blks):
        blk = start_blk + i
        off = i * SECTOR
        buf[off : off + 8] = bay_tag
        struct.pack_into("<Q", buf, off + 8, blk)
        p_off = ((blk * 4093) ^ bay_seed) % span
        buf[off + 16 : off + SECTOR] = mv_pool[p_off : p_off + SECTOR - 16]
    return buf


def verify_integrity_chunk(buf: bytes | bytearray, expected_tag: bytes, start_blk: int) -> int:
    mismatches = 0
    for i in range(len(buf) // SECTOR):
        off = i * SECTOR
        if buf[off : off + 8] != expected_tag or struct.unpack_from("<Q", buf, off + 8)[0] != start_blk + i:
            mismatches += 1
    return mismatches
