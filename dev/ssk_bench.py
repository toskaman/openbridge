"""Safe, non-destructive Windows benchmark and thermal telemetry runner for the
SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station.

Measures unbuffered sequential throughput, aligned 4 KiB random IOPS/latency,
simultaneous dual-bay peak throughput, and sustained dual-bay thermal behavior
using Win32 ``FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH`` I/O via
``ctypes.windll.kernel32``, PowerShell storage/PnP probes, CrystalDiskInfo
NVMe SMART sampling, and Windows System Event Log verification.

All disk activity is strictly confined to ``<DRIVE>:\\_ob_ssk_bench`` temporary
directories, which are always removed in ``finally:`` blocks. Raw physical
drives are never opened and existing user files are never touched.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import multiprocessing
import os
from pathlib import Path
import platform
import queue
import random
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Iterator


BENCH_DIR_NAME = "_ob_ssk_bench"
MIN_FREE_BYTES = 10 * 1024 * 1024 * 1024  # 10 GiB safety floor
BYTES_PER_MIB = 1024 * 1024
BLOCK_4K = 4096
STRESS_PASS_MIB = 512

DEFAULT_DRIVES = "G,F"
DEFAULT_SEQ_MIB = 1024
DEFAULT_RAND_MIB = 512
DEFAULT_RAND_OPS = 2000
DEFAULT_STRESS_S = 120
DEFAULT_COOLDOWN_S = 30
DEFAULT_SAMPLE_INTERVAL_S = 30
DEFAULT_OUT_PATH = Path("artifacts/bench/ssk_dk204_windows.json")
DEFAULT_CDI_EXE = r"C:\Program Files\CrystalDiskInfo\DiskInfo64.exe"
DEFAULT_CDI_TXT = r"C:\Program Files\CrystalDiskInfo\DiskInfo.txt"

# Win32 CreateFileW / VirtualAlloc constants
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
CREATE_ALWAYS = 2
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x00000080
FILE_FLAG_WRITE_THROUGH = 0x80000000
FILE_FLAG_NO_BUFFERING = 0x20000000
FILE_FLAG_RANDOM_ACCESS = 0x10000000
FILE_FLAG_SEQUENTIAL_SCAN = 0x08000000
FILE_BEGIN = 0

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

_KERNEL32_CONFIGURED = False


# ---------------------------------------------------------------------------
# Statistics, environment, and provenance helpers
# ---------------------------------------------------------------------------


def _percentile(values: list[float], pct: float) -> float:
    """Compute a linear-interpolated percentile rounded to 4 decimals."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 4)
    idx = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return round(ordered[lo], 4)
    frac = idx - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 4)


def _latency_summary(latencies_ms: list[float]) -> dict[str, float]:
    """Summarize latency samples in milliseconds."""
    return {
        "p50_ms": _percentile(latencies_ms, 50.0),
        "p95_ms": _percentile(latencies_ms, 95.0),
        "max_ms": round(max(latencies_ms), 4) if latencies_ms else 0.0,
    }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect_environment() -> dict[str, Any]:
    """Collect host runtime metadata."""
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "pointer_bits": ctypes.sizeof(ctypes.c_void_p) * 8,
        "cpu_count": os.cpu_count(),
    }


def collect_provenance() -> dict[str, Any]:
    """Collect git commit SHA and UTC timestamp for benchmark provenance."""
    generated_utc = _utc_now_iso()
    sha: str | None = None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        sha = proc.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        sha = None
    return {
        "sha": sha,
        "generated_utc": generated_utc,
    }


# ---------------------------------------------------------------------------
# Drive validation & safety guards
# ---------------------------------------------------------------------------


def parse_drive_letters(raw: str) -> list[str]:
    """Parse and validate comma-separated Windows drive letters (e.g. 'G,F')."""
    letters: list[str] = []
    seen: set[str] = set()
    for part in raw.split(","):
        cleaned = part.strip().rstrip("\\/").rstrip(":").upper()
        if not cleaned:
            continue
        if len(cleaned) != 1 or not ("A" <= cleaned <= "Z"):
            raise ValueError(
                f"Invalid drive letter {part!r}; expected single ASCII letter A-Z "
                "(raw physical device paths are strictly forbidden)."
            )
        if cleaned in seen:
            raise ValueError(f"Duplicate drive letter {cleaned!r} in --drives.")
        seen.add(cleaned)
        letters.append(cleaned)
    if not letters:
        raise ValueError("At least one valid drive letter must be specified.")
    return letters


def _drive_root(letter: str) -> Path:
    return Path(f"{letter}:\\")


def _bench_dir_for_drive(letter: str) -> Path:
    return Path(f"{letter}:\\{BENCH_DIR_NAME}")


def _is_safe_bench_dir(path: Path, letter: str) -> bool:
    """Confirm *path* is strictly ``<DRIVE>:\\_ob_ssk_bench``."""
    expected = f"{letter.upper()}:\\{BENCH_DIR_NAME}"
    return os.path.normcase(str(path)) == os.path.normcase(expected)


def verify_drive_preconditions(
    drives: list[str],
    min_free_bytes: int = MIN_FREE_BYTES,
) -> dict[str, dict[str, Any]]:
    """Verify every target drive exists and has sufficient free space."""
    report: dict[str, dict[str, Any]] = {}
    for letter in drives:
        root = _drive_root(letter)
        if not root.exists() or not root.is_dir():
            raise RuntimeError(f"Drive {letter}:\\ does not exist or is not accessible.")
        usage = shutil.disk_usage(root)
        if usage.free < min_free_bytes:
            free_gib = usage.free / (1024**3)
            req_gib = min_free_bytes / (1024**3)
            raise RuntimeError(
                f"Drive {letter}:\\ has only {free_gib:.2f} GiB free; "
                f"at least {req_gib:.2f} GiB is required before benchmarking."
            )
        report[f"{letter}:"] = {
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "free_gib": round(usage.free / (1024**3), 2),
        }
    return report


def cleanup_bench_dir(letter: str) -> dict[str, Any]:
    """Remove ``<DRIVE>:\\_ob_ssk_bench`` safely, retrying briefly on transient locks."""
    bench_dir = _bench_dir_for_drive(letter)
    if not _is_safe_bench_dir(bench_dir, letter):
        return {
            "drive": f"{letter}:",
            "path": str(bench_dir),
            "removed": False,
            "error": "Refused to remove path failing safety guard.",
        }
    if not bench_dir.exists():
        return {
            "drive": f"{letter}:",
            "path": str(bench_dir),
            "removed": True,
            "error": None,
        }

    last_err: str | None = None
    for attempt in range(5):
        try:
            shutil.rmtree(bench_dir)
            if not bench_dir.exists():
                return {
                    "drive": f"{letter}:",
                    "path": str(bench_dir),
                    "removed": True,
                    "error": None,
                }
        except OSError as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            time.sleep(0.25 * (attempt + 1))

    return {
        "drive": f"{letter}:",
        "path": str(bench_dir),
        "removed": not bench_dir.exists(),
        "error": last_err,
    }


# ---------------------------------------------------------------------------
# Win32 Unbuffered I/O Kernel (ctypes.windll.kernel32)
# ---------------------------------------------------------------------------


def _get_kernel32() -> Any:
    """Return ``ctypes.windll.kernel32`` with explicit 64-bit safe prototypes."""
    global _KERNEL32_CONFIGURED
    if sys.platform != "win32":
        raise RuntimeError("Win32 unbuffered I/O requires Windows (sys.platform == 'win32').")

    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    if not _KERNEL32_CONFIGURED:
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE

        kernel32.WriteFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.WriteFile.restype = wintypes.BOOL

        kernel32.ReadFile.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p,
        ]
        kernel32.ReadFile.restype = wintypes.BOOL

        kernel32.SetFilePointerEx.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int64,
            ctypes.POINTER(ctypes.c_int64),
            wintypes.DWORD,
        ]
        kernel32.SetFilePointerEx.restype = wintypes.BOOL

        kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
        kernel32.FlushFileBuffers.restype = wintypes.BOOL

        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        kernel32.VirtualAlloc.argtypes = [
            ctypes.c_void_p,
            ctypes.c_size_t,
            wintypes.DWORD,
            wintypes.DWORD,
        ]
        kernel32.VirtualAlloc.restype = ctypes.c_void_p

        kernel32.VirtualFree.argtypes = [
            ctypes.c_void_p,
            ctypes.c_size_t,
            wintypes.DWORD,
        ]
        kernel32.VirtualFree.restype = wintypes.BOOL

        _KERNEL32_CONFIGURED = True

    return kernel32


def _invalid_handle_value() -> int:
    return int(ctypes.c_void_p(-1).value or 0)


def _deterministic_incompressible_bytes(size: int, seed: int = 42) -> bytes:
    """Generate deterministic incompressible pseudo-random bytes of length *size*."""
    rng = random.Random(seed)
    if hasattr(rng, "randbytes"):
        return rng.randbytes(size)
    # Fallback for older Python runtimes lacking Random.randbytes
    words = size // 8
    rem = size % 8
    buf = bytearray(size)
    offset = 0
    for _ in range(words):
        buf[offset : offset + 8] = rng.getrandbits(64).to_bytes(8, "little")
        offset += 8
    if rem:
        buf[offset:] = rng.getrandbits(rem * 8).to_bytes(rem, "little")
    return bytes(buf)


@contextmanager
def _virtual_alloc_buffer(size: int) -> Iterator[int]:
    """Allocate a page-aligned Win32 buffer via ``VirtualAlloc`` and free in ``finally``."""
    kernel32 = _get_kernel32()
    ptr = kernel32.VirtualAlloc(None, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
    if not ptr:
        raise ctypes.WinError()
    try:
        yield int(ptr)
    finally:
        ok = kernel32.VirtualFree(ctypes.c_void_p(ptr), 0, MEM_RELEASE)
        if not ok:
            # Avoid masking an active exception while still surfacing cleanup errors
            if sys.exc_info()[0] is None:
                raise ctypes.WinError()


@contextmanager
def _open_unbuffered_file(
    path: str | Path,
    access: int,
    disposition: int,
    extra_flags: int,
) -> Iterator[int]:
    """Open a Win32 file handle with ``FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH``."""
    kernel32 = _get_kernel32()
    flags = FILE_ATTRIBUTE_NORMAL | FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH | extra_flags
    handle = kernel32.CreateFileW(
        str(path),
        access,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        disposition,
        flags,
        None,
    )
    if not handle or int(handle) == _invalid_handle_value():
        raise ctypes.WinError()
    try:
        yield int(handle)
    finally:
        kernel32.CloseHandle(handle)


def seq_write(
    path: str | Path,
    total_mib: int,
    chunk_mib: int = 1,
) -> dict[str, Any]:
    """Perform unbuffered sequential writes bypassing the Windows page cache.

    ``mb_s`` is reported in MiB/s (1024 * 1024 bytes per second).
    """
    if total_mib < 1 or chunk_mib < 1:
        raise ValueError("total_mib and chunk_mib must be >= 1.")

    from ctypes import wintypes

    kernel32 = _get_kernel32()
    chunk_bytes = chunk_mib * BYTES_PER_MIB
    total_bytes = total_mib * BYTES_PER_MIB
    payload = _deterministic_incompressible_bytes(chunk_bytes, seed=42)
    sha256_head = hashlib.sha256(payload).hexdigest()

    written_total = 0
    written_now = wintypes.DWORD(0)

    with _virtual_alloc_buffer(chunk_bytes) as buf_ptr:
        ctypes.memmove(buf_ptr, payload, chunk_bytes)
        with _open_unbuffered_file(
            path,
            GENERIC_WRITE,
            CREATE_ALWAYS,
            FILE_FLAG_SEQUENTIAL_SCAN,
        ) as handle:
            t0 = time.perf_counter()
            remaining = total_bytes
            while remaining > 0:
                to_write = chunk_bytes if remaining >= chunk_bytes else remaining
                if to_write % BLOCK_4K != 0:
                    raise ValueError(f"Unbuffered write size {to_write} is not 4 KiB aligned.")
                ok = kernel32.WriteFile(
                    handle,
                    ctypes.c_void_p(buf_ptr),
                    to_write,
                    ctypes.byref(written_now),
                    None,
                )
                if not ok:
                    raise ctypes.WinError()
                if written_now.value != to_write:
                    raise OSError(
                        f"Short write on {path}: expected {to_write} bytes, wrote {written_now.value}."
                    )
                written_total += written_now.value
                remaining -= to_write

            if not kernel32.FlushFileBuffers(handle):
                raise ctypes.WinError()
            elapsed = max(time.perf_counter() - t0, 1e-9)

    written_mib = written_total / BYTES_PER_MIB
    return {
        "mib": round(written_mib, 4),
        "elapsed_s": round(elapsed, 4),
        "mb_s": round(written_mib / elapsed, 2),
        "sha256_head": sha256_head,
    }


def seq_read(
    path: str | Path,
    total_mib: int,
    chunk_mib: int = 1,
) -> dict[str, Any]:
    """Perform unbuffered sequential reads bypassing the Windows page cache.

    ``mb_s`` is reported in MiB/s (1024 * 1024 bytes per second).
    """
    if total_mib < 1 or chunk_mib < 1:
        raise ValueError("total_mib and chunk_mib must be >= 1.")

    from ctypes import wintypes

    kernel32 = _get_kernel32()
    chunk_bytes = chunk_mib * BYTES_PER_MIB
    total_bytes = total_mib * BYTES_PER_MIB

    read_total = 0
    read_now = wintypes.DWORD(0)

    with _virtual_alloc_buffer(chunk_bytes) as buf_ptr:
        with _open_unbuffered_file(
            path,
            GENERIC_READ,
            OPEN_EXISTING,
            FILE_FLAG_SEQUENTIAL_SCAN,
        ) as handle:
            t0 = time.perf_counter()
            remaining = total_bytes
            while remaining > 0:
                to_read = chunk_bytes if remaining >= chunk_bytes else remaining
                if to_read % BLOCK_4K != 0:
                    raise ValueError(f"Unbuffered read size {to_read} is not 4 KiB aligned.")
                ok = kernel32.ReadFile(
                    handle,
                    ctypes.c_void_p(buf_ptr),
                    to_read,
                    ctypes.byref(read_now),
                    None,
                )
                if not ok:
                    raise ctypes.WinError()
                if read_now.value == 0:
                    break
                read_total += read_now.value
                remaining -= read_now.value
            elapsed = max(time.perf_counter() - t0, 1e-9)

    if read_total < total_bytes:
        raise OSError(
            f"Short read on {path}: expected {total_bytes} bytes, read {read_total}."
        )

    read_mib = read_total / BYTES_PER_MIB
    return {
        "mib": round(read_mib, 4),
        "elapsed_s": round(elapsed, 4),
        "mb_s": round(read_mib / elapsed, 2),
    }


def rand_4k(
    path: str | Path,
    file_mib: int,
    ops: int,
    write: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Perform 4096-byte aligned random unbuffered reads or writes via ``SetFilePointerEx``."""
    if file_mib < 1 or ops < 1:
        raise ValueError("file_mib and ops must be >= 1.")

    from ctypes import wintypes

    file_path = Path(path)
    required_bytes = file_mib * BYTES_PER_MIB
    if not file_path.exists() or file_path.stat().st_size < required_bytes:
        seq_write(file_path, file_mib, chunk_mib=1)

    num_blocks = required_bytes // BLOCK_4K
    rng = random.Random(seed)
    offsets = [rng.randrange(num_blocks) * BLOCK_4K for _ in range(ops)]

    kernel32 = _get_kernel32()
    access = (GENERIC_READ | GENERIC_WRITE) if write else GENERIC_READ
    transferred = wintypes.DWORD(0)
    new_pos = ctypes.c_int64(0)
    latencies_ms: list[float] = []

    with _virtual_alloc_buffer(BLOCK_4K) as buf_ptr:
        if write:
            block_payload = _deterministic_incompressible_bytes(BLOCK_4K, seed=seed ^ 0xA5A5)
            ctypes.memmove(buf_ptr, block_payload, BLOCK_4K)

        with _open_unbuffered_file(
            file_path,
            access,
            OPEN_EXISTING,
            FILE_FLAG_RANDOM_ACCESS,
        ) as handle:
            t_total_start = time.perf_counter()
            for offset in offsets:
                t_op = time.perf_counter()
                if not kernel32.SetFilePointerEx(
                    handle,
                    ctypes.c_int64(offset),
                    ctypes.byref(new_pos),
                    FILE_BEGIN,
                ):
                    raise ctypes.WinError()

                if write:
                    ok = kernel32.WriteFile(
                        handle,
                        ctypes.c_void_p(buf_ptr),
                        BLOCK_4K,
                        ctypes.byref(transferred),
                        None,
                    )
                else:
                    ok = kernel32.ReadFile(
                        handle,
                        ctypes.c_void_p(buf_ptr),
                        BLOCK_4K,
                        ctypes.byref(transferred),
                        None,
                    )
                if not ok:
                    raise ctypes.WinError()
                if transferred.value != BLOCK_4K:
                    op_name = "write" if write else "read"
                    raise OSError(
                        f"Short 4K {op_name} at offset {offset} on {file_path}: "
                        f"{transferred.value}/{BLOCK_4K} bytes."
                    )
                latencies_ms.append((time.perf_counter() - t_op) * 1000.0)

            if write and not kernel32.FlushFileBuffers(handle):
                raise ctypes.WinError()
            elapsed = max(time.perf_counter() - t_total_start, 1e-9)

    iops = ops / elapsed
    mb_s = (ops * BLOCK_4K / BYTES_PER_MIB) / elapsed
    return {
        "ops": ops,
        "elapsed_s": round(elapsed, 4),
        "iops": round(iops, 2),
        "mb_s": round(mb_s, 4),
        **_latency_summary(latencies_ms),
    }


# ---------------------------------------------------------------------------
# PowerShell storage / PnP probes & System Event Log queries
# ---------------------------------------------------------------------------


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _run_powershell_json(
    script: str,
    timeout_s: int = 30,
    extra_env: dict[str, str] | None = None,
) -> tuple[Any, str | None]:
    """Execute a PowerShell command that emits JSON on stdout."""
    full_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "$ProgressPreference = 'SilentlyContinue'\n"
        + script
    )
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)

    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                full_script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=env,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"

    stdout = proc.stdout.strip().lstrip("\ufeff")
    stderr = proc.stderr.strip()
    if proc.returncode != 0 and not stdout:
        return None, f"PowerShell exited {proc.returncode}: {stderr}"
    if not stdout:
        return None, stderr or None

    try:
        return json.loads(stdout), (stderr or None)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON from PowerShell: {exc}; raw={stdout[:300]!r}"


def probe_windows_disks() -> dict[str, Any]:
    """Query Windows storage stack and RTL9210 USB PnP devices via PowerShell."""
    ps_script = r"""
$result = [ordered]@{
    disks = @(try {
        Get-Disk | Select-Object Number, FriendlyName, Model, SerialNumber, UniqueId, BusType, Size, OperationalStatus, HealthStatus, PartitionStyle
    } catch { @() })
    partitions = @(try {
        Get-Partition | Where-Object { $_.DriveLetter } | Select-Object DiskNumber, PartitionNumber, DriveLetter, Size, Type
    } catch { @() })
    volumes = @(try {
        Get-Volume | Where-Object { $_.DriveLetter } | Select-Object DriveLetter, FileSystemLabel, FileSystem, Size, SizeRemaining, HealthStatus, OperationalStatus
    } catch { @() })
    physical_disks = @(try {
        Get-PhysicalDisk | Select-Object DeviceId, FriendlyName, Model, SerialNumber, UniqueId, BusType, MediaType, HealthStatus, Size
    } catch { @() })
    reliability_counters = @(try {
        Get-PhysicalDisk | ForEach-Object {
            $pd = $_
            $rc = $null
            try { $rc = $pd | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue } catch {}
            if ($rc) {
                [pscustomobject]@{
                    DeviceId = $pd.DeviceId
                    FriendlyName = $pd.FriendlyName
                    SerialNumber = $pd.SerialNumber
                    BusType = [string]$pd.BusType
                    Temperature = $rc.Temperature
                    TemperatureMax = $rc.TemperatureMax
                    ReadErrorsTotal = $rc.ReadErrorsTotal
                    WriteErrorsTotal = $rc.WriteErrorsTotal
                    Wear = $rc.Wear
                    PowerOnHours = $rc.PowerOnHours
                }
            }
        }
    } catch { @() })
    pnp_rtl9210 = @(try {
        Get-PnpDevice -ErrorAction SilentlyContinue |
            Where-Object { $_.InstanceId -like 'USB\VID_0BDA&PID_9210*' } |
            Select-Object InstanceId, FriendlyName, Status, Class, Present, Manufacturer
    } catch { @() })
}
$result | ConvertTo-Json -Depth 5 -Compress
"""
    data, err = _run_powershell_json(ps_script, timeout_s=30)
    if not isinstance(data, dict):
        return {
            "sampled_utc": _utc_now_iso(),
            "ok": False,
            "error": err or "PowerShell probe returned no data.",
            "disks": [],
            "partitions": [],
            "volumes": [],
            "physical_disks": [],
            "reliability_counters": [],
            "pnp_rtl9210": [],
        }

    return {
        "sampled_utc": _utc_now_iso(),
        "ok": True,
        "error": err,
        "disks": _as_list(data.get("disks")),
        "partitions": _as_list(data.get("partitions")),
        "volumes": _as_list(data.get("volumes")),
        "physical_disks": _as_list(data.get("physical_disks")),
        "reliability_counters": _as_list(data.get("reliability_counters")),
        "pnp_rtl9210": _as_list(data.get("pnp_rtl9210")),
    }


def query_system_events(since_iso: str) -> dict[str, Any]:
    """Query Windows System Event Log for disk, NTFS, and UASPStor events since *since_iso*."""
    ps_script = r"""
$since = [datetimeoffset]::Parse($env:OB_SINCE_ISO).LocalDateTime
$diskIds = @(7, 51, 153, 157, 158)
$ntfsIds = @(50, 140)
$events = @()
try {
    $raw = Get-WinEvent -FilterHashtable @{
        LogName = 'System'
        StartTime = $since
        ProviderName = @('disk', 'Microsoft-Windows-Ntfs', 'UASPStor')
    } -ErrorAction SilentlyContinue
    if ($raw) {
        $events = @($raw | Where-Object {
            ($_.ProviderName -eq 'disk' -and ($diskIds -contains $_.Id)) -or
            ($_.ProviderName -eq 'Microsoft-Windows-Ntfs' -and ($ntfsIds -contains $_.Id)) -or
            ($_.ProviderName -eq 'UASPStor')
        } | ForEach-Object {
            [pscustomobject]@{
                time_created = $_.TimeCreated.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
                provider = $_.ProviderName
                id = $_.Id
                level = $_.Level
                level_display_name = $_.LevelDisplayName
                message = if ($_.Message) { ($_.Message -replace '\s+', ' ').Trim() } else { '' }
            }
        })
    }
} catch {
    Write-Error $_
    exit 1
}
[pscustomobject]@{ events = $events } | ConvertTo-Json -Depth 4 -Compress
"""
    data, err = _run_powershell_json(
        ps_script,
        timeout_s=30,
        extra_env={"OB_SINCE_ISO": since_iso},
    )
    if not isinstance(data, dict):
        return {
            "since_iso": since_iso,
            "queried_utc": _utc_now_iso(),
            "ok": False,
            "error": err or "Event log query failed.",
            "total_count": 0,
            "errors": 0,
            "warnings": 0,
            "events": [],
        }

    events = _as_list(data.get("events"))
    error_count = sum(1 for ev in events if isinstance(ev, dict) and ev.get("level") in (1, 2))
    warning_count = sum(1 for ev in events if isinstance(ev, dict) and ev.get("level") == 3)
    return {
        "since_iso": since_iso,
        "queried_utc": _utc_now_iso(),
        "ok": True,
        "error": err,
        "total_count": len(events),
        "errors": error_count,
        "warnings": warning_count,
        "events": events,
    }


# ---------------------------------------------------------------------------
# CrystalDiskInfo (/CopyExit) sampling & DiskInfo.txt parser
# ---------------------------------------------------------------------------

_RE_DRIVE_HEADER = re.compile(r"^\s*\((\d+)\)\s+(.+?)\s*$")
_RE_SEPARATOR = re.compile(r"^\s*-{20,}\s*$")
_RE_SUBSECTION = re.compile(r"^\s*--\s*([A-Za-z0-9_.\s]+?)\s*-{2,}\s*$")
_RE_HEX_ROW = re.compile(r"^\s*([0-9A-Fa-f]{2,4}):\s+((?:[0-9A-Fa-f]{2}(?:\s+|$))+)")
_RE_TEMP_C = re.compile(r"(-?\d+)\s*(?:°\s*)?C\b", re.IGNORECASE)
_RE_INT = re.compile(r"(\d[\d,]*)")
_RE_GB_VAL = re.compile(r"([\d,.]+)\s*(TB|GB|MB)?", re.IGNORECASE)
_RE_DRIVE_LETTER = re.compile(r"\b([A-Za-z]:)")


def _parse_int_field(raw: str | None) -> int | None:
    if not raw or "----" in raw:
        return None
    m = _RE_INT.search(raw)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def _parse_gb_field(raw: str | None) -> float | None:
    if not raw or "----" in raw:
        return None
    m = _RE_GB_VAL.search(raw)
    if not m:
        return None
    value = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "GB").upper()
    if unit == "TB":
        value *= 1024.0
    elif unit == "MB":
        value /= 1024.0
    return round(value, 2)


def _parse_temp_field(raw: str | None) -> int | None:
    if not raw or "----" in raw:
        return None
    m = _RE_TEMP_C.search(raw)
    if not m:
        return None
    return int(m.group(1))


def _parse_nvme_smart_hex(lines: list[str]) -> dict[str, int | None]:
    """Parse ``-- SMART_NVME --`` hex dump for composite and sensor 1/2 temperatures.

    NVMe Log Page 02h offsets:
      - ``+0x01..+0x02``: Composite Temperature (uint16 LE, Kelvin)
      - ``+0xC8..+0xC9``: Temperature Sensor 1 (uint16 LE, Kelvin)
      - ``+0xCA..+0xCB``: Temperature Sensor 2 (uint16 LE, Kelvin)
    """
    mem: dict[int, int] = {}
    for line in lines:
        m = _RE_HEX_ROW.match(line)
        if not m:
            continue
        base = int(m.group(1), 16)
        tokens = m.group(2).split()
        for idx, tok in enumerate(tokens):
            mem[base + idx] = int(tok, 16)

    def _u16_kelvin(offset: int) -> tuple[int | None, int | None]:
        if offset not in mem or (offset + 1) not in mem:
            return None, None
        kelvin = mem[offset] | (mem[offset + 1] << 8)
        if kelvin == 0:
            return 0, None
        return kelvin, kelvin - 273

    comp_k, comp_c = _u16_kelvin(0x01)
    s1_k, s1_c = _u16_kelvin(0xC8)
    s2_k, s2_c = _u16_kelvin(0xCA)
    return {
        "nvme_composite_k": comp_k,
        "nvme_composite_c": comp_c,
        "nvme_sensor1_k": s1_k,
        "nvme_sensor1_c": s1_c,
        "nvme_sensor2_k": s2_k,
        "nvme_sensor2_c": s2_c,
    }


def _split_cdi_drive_sections(text: str) -> list[list[str]]:
    """Split CrystalDiskInfo ``DiskInfo.txt`` into per-drive line blocks."""
    lines = text.splitlines()
    start_indices: list[int] = []

    for idx in range(len(lines) - 2):
        if (
            _RE_SEPARATOR.match(lines[idx])
            and _RE_DRIVE_HEADER.match(lines[idx + 1])
            and _RE_SEPARATOR.match(lines[idx + 2])
        ):
            start_indices.append(idx + 1)

    if start_indices:
        sections: list[list[str]] = []
        for pos, start in enumerate(start_indices):
            end = start_indices[pos + 1] - 1 if pos + 1 < len(start_indices) else len(lines)
            sections.append(lines[start:end])
        return sections

    # Fallback: split on dashed separator lines and retain chunks containing a Model key
    fallback_sections: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if _RE_SEPARATOR.match(line):
            if any(re.match(r"^\s*Model\s*:", row, re.IGNORECASE) for row in current):
                fallback_sections.append(current)
            current = []
        else:
            current.append(line)
    if any(re.match(r"^\s*Model\s*:", row, re.IGNORECASE) for row in current):
        fallback_sections.append(current)
    return fallback_sections


def parse_cdi_text(
    text: str,
    target_drives: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Parse CrystalDiskInfo ``DiskInfo.txt`` text and extract target/USB UASP drives."""
    wanted = {d.upper().rstrip("\\") for d in (target_drives or {"G:", "F:"})}
    wanted = {d if d.endswith(":") else f"{d}:" for d in wanted}

    parsed: list[dict[str, Any]] = []
    for section_lines in _split_cdi_drive_sections(text):
        meta: dict[str, str] = {}
        nvme_lines: list[str] = []
        in_subsection: str | None = None

        for line in section_lines:
            sub_match = _RE_SUBSECTION.match(line)
            if sub_match:
                in_subsection = sub_match.group(1).strip().upper()
                continue

            if in_subsection == "SMART_NVME":
                nvme_lines.append(line)
                continue

            if in_subsection is None and ":" in line:
                key, _, val = line.partition(":")
                key_norm = key.strip().lower()
                val_norm = val.strip()
                if key_norm and key_norm not in meta:
                    meta[key_norm] = val_norm

        if not meta.get("model"):
            continue

        drive_letter_raw = meta.get("drive letter", "")
        drive_tokens = [tok.upper() for tok in _RE_DRIVE_LETTER.findall(drive_letter_raw)]
        interface = meta.get("interface", "")
        is_target_letter = any(tok in wanted for tok in drive_tokens)
        is_usb_uasp = ("uasp" in interface.lower()) or ("usb" in interface.lower())
        if not (is_target_letter or is_usb_uasp):
            continue

        nvme_temps = _parse_nvme_smart_hex(nvme_lines)
        temp_c = _parse_temp_field(meta.get("temperature"))
        if temp_c is None and nvme_temps["nvme_composite_c"] is not None:
            temp_c = nvme_temps["nvme_composite_c"]

        standard = meta.get("standard") or meta.get("major version") or ""
        reads_raw = meta.get("host reads") or meta.get("total host reads")
        writes_raw = meta.get("host writes") or meta.get("total host writes")

        entry: dict[str, Any] = {
            "model": meta.get("model", ""),
            "firmware": meta.get("firmware", ""),
            "serial_number": meta.get("serial number", ""),
            "interface": interface,
            "standard": standard,
            "temperature_c": temp_c,
            "health_status": meta.get("health status", ""),
            "power_on_hours": _parse_int_field(meta.get("power on hours")),
            "host_reads_gb": _parse_gb_field(reads_raw),
            "host_writes_gb": _parse_gb_field(writes_raw),
            "drive_letter": drive_letter_raw,
            "drive_letters": drive_tokens,
            "nvme_sensor1_c": nvme_temps["nvme_sensor1_c"],
            "nvme_sensor2_c": nvme_temps["nvme_sensor2_c"],
            "nvme_sensor1_k": nvme_temps["nvme_sensor1_k"],
            "nvme_sensor2_k": nvme_temps["nvme_sensor2_k"],
        }
        parsed.append(entry)

    return parsed


def sample_cdi(
    cdi_exe: str = DEFAULT_CDI_EXE,
    cdi_txt: str = DEFAULT_CDI_TXT,
    target_drives: set[str] | None = None,
) -> dict[str, Any]:
    """Run ``DiskInfo64.exe /CopyExit`` and parse ``DiskInfo.txt`` for target drives."""
    sampled_utc = _utc_now_iso()
    exe_path = Path(cdi_exe)
    txt_path = Path(cdi_txt)

    if not exe_path.exists():
        return {
            "sampled_utc": sampled_utc,
            "ok": False,
            "error": f"CrystalDiskInfo executable not found at {exe_path}",
            "drives": [],
        }

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            [str(exe_path), "/CopyExit"],
            cwd=str(exe_path.parent),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "sampled_utc": sampled_utc,
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "drives": [],
        }
    elapsed_s = round(time.perf_counter() - t0, 3)

    if not txt_path.exists():
        return {
            "sampled_utc": sampled_utc,
            "ok": False,
            "returncode": proc.returncode,
            "elapsed_s": elapsed_s,
            "error": f"CrystalDiskInfo report not found at {txt_path}",
            "drives": [],
        }

    raw_bytes = txt_path.read_bytes()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("cp1252", errors="replace")

    drives = parse_cdi_text(text, target_drives=target_drives)
    return {
        "sampled_utc": sampled_utc,
        "ok": True,
        "returncode": proc.returncode,
        "elapsed_s": elapsed_s,
        "error": None if proc.returncode == 0 else f"DiskInfo64 exited {proc.returncode}",
        "drives": drives,
    }


# ---------------------------------------------------------------------------
# Multiprocessing workers (top-level for Windows 'spawn' picklability)
# ---------------------------------------------------------------------------


def _dual_peak_worker(
    drive: str,
    file_path_str: str,
    mode: str,
    seq_mib: int,
    barrier: Any,
    result_queue: Any,
) -> None:
    """Synchronized dual-bay sequential read/write worker."""
    try:
        barrier.wait(timeout=30.0)
        if mode == "write":
            res = seq_write(file_path_str, seq_mib, chunk_mib=1)
        elif mode == "read":
            res = seq_read(file_path_str, seq_mib, chunk_mib=1)
        else:
            raise ValueError(f"Unsupported dual peak mode: {mode!r}")
        result_queue.put({"drive": drive, "ok": True, "result": res, "error": None})
    except Exception as exc:
        result_queue.put(
            {
                "drive": drive,
                "ok": False,
                "result": None,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )


def _dual_stress_worker(
    drive: str,
    file_path_str: str,
    pass_mib: int,
    barrier: Any,
    stop_event: Any,
    result_queue: Any,
) -> None:
    """Continuously loop sequential write + read passes until *stop_event* is set."""
    passes: list[dict[str, Any]] = []
    errors: list[str] = []
    pass_idx = 0
    total_write_mib = 0.0
    total_read_mib = 0.0
    write_speeds: list[float] = []
    read_speeds: list[float] = []

    try:
        barrier.wait(timeout=30.0)
        t_start = time.perf_counter()
        while not stop_event.is_set():
            pass_idx += 1
            w_res = seq_write(file_path_str, pass_mib, chunk_mib=1)
            total_write_mib += w_res["mib"]
            write_speeds.append(w_res["mb_s"])
            passes.append(
                {
                    "pass": pass_idx,
                    "op": "write",
                    "timestamp_utc": _utc_now_iso(),
                    "mib": w_res["mib"],
                    "elapsed_s": w_res["elapsed_s"],
                    "mb_s": w_res["mb_s"],
                }
            )
            if stop_event.is_set():
                break

            r_res = seq_read(file_path_str, pass_mib, chunk_mib=1)
            total_read_mib += r_res["mib"]
            read_speeds.append(r_res["mb_s"])
            passes.append(
                {
                    "pass": pass_idx,
                    "op": "read",
                    "timestamp_utc": _utc_now_iso(),
                    "mib": r_res["mib"],
                    "elapsed_s": r_res["elapsed_s"],
                    "mb_s": r_res["mb_s"],
                }
            )
        wall_s = round(time.perf_counter() - t_start, 4)
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        wall_s = 0.0

    summary = {
        "drive": drive,
        "ok": len(errors) == 0,
        "errors": errors,
        "wall_elapsed_s": wall_s,
        "passes_completed": pass_idx,
        "total_write_mib": round(total_write_mib, 2),
        "total_read_mib": round(total_read_mib, 2),
        "avg_write_mb_s": round(sum(write_speeds) / len(write_speeds), 2) if write_speeds else 0.0,
        "min_write_mb_s": round(min(write_speeds), 2) if write_speeds else 0.0,
        "max_write_mb_s": round(max(write_speeds), 2) if write_speeds else 0.0,
        "avg_read_mb_s": round(sum(read_speeds) / len(read_speeds), 2) if read_speeds else 0.0,
        "min_read_mb_s": round(min(read_speeds), 2) if read_speeds else 0.0,
        "max_read_mb_s": round(max(read_speeds), 2) if read_speeds else 0.0,
        "passes": passes,
    }
    result_queue.put(summary)


def _collect_worker_results(
    procs: list[multiprocessing.Process],
    result_queue: Any,
    timeout_s: float = 300.0,
) -> list[dict[str, Any]]:
    """Drain *result_queue* before joining workers to prevent pipe-buffer deadlocks."""
    results: list[dict[str, Any]] = []
    deadline = time.monotonic() + timeout_s

    while len(results) < len(procs) and time.monotonic() < deadline:
        try:
            item = result_queue.get(timeout=0.5)
            results.append(item)
        except queue.Empty:
            if all(not p.is_alive() for p in procs):
                # Give queue feeder a brief moment to flush remaining items
                try:
                    results.append(result_queue.get(timeout=1.0))
                except queue.Empty:
                    break

    for p in procs:
        p.join(timeout=15.0)
        if p.is_alive():
            p.terminate()
            p.join(timeout=5.0)

    return results


# ---------------------------------------------------------------------------
# Benchmark phases & orchestrator
# ---------------------------------------------------------------------------


def _run_single_bay_phase(
    drive: str,
    seq_mib: int,
    rand_mib: int,
    rand_ops: int,
    cdi_exe: str,
    cdi_txt: str,
    target_drives: set[str],
) -> dict[str, Any]:
    """Run sequential write/read and random 4K read/write on a single bay."""
    bench_dir = _bench_dir_for_drive(drive)
    seq_file = bench_dir / "single_seq.bin"
    rand_file = seq_file if seq_mib >= rand_mib else (bench_dir / "single_rand.bin")

    try:
        w_res = seq_write(seq_file, seq_mib, chunk_mib=1)
        r_res = seq_read(seq_file, seq_mib, chunk_mib=1)
        if rand_file != seq_file:
            seq_write(rand_file, rand_mib, chunk_mib=1)
        rand_r_res = rand_4k(rand_file, rand_mib, rand_ops, write=False, seed=42)
        rand_w_res = rand_4k(rand_file, rand_mib, rand_ops, write=True, seed=1337)
    finally:
        for tmp_path in {seq_file, rand_file}:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass

    cdi_after = sample_cdi(cdi_exe=cdi_exe, cdi_txt=cdi_txt, target_drives=target_drives)
    return {
        "drive": f"{drive}:",
        "seq_write": w_res,
        "seq_read": r_res,
        "rand_4k_read": rand_r_res,
        "rand_4k_write": rand_w_res,
        "cdi_after": cdi_after,
    }


def _run_dual_peak_phase(
    drives: list[str],
    seq_mib: int,
    cdi_exe: str,
    cdi_txt: str,
    target_drives: set[str],
) -> dict[str, Any]:
    """Run synchronized dual-bay sequential write then sequential read."""
    ctx = multiprocessing.get_context("spawn")
    file_map = {d: _bench_dir_for_drive(d) / "dual_peak.bin" for d in drives[:2]}

    def _run_mode(mode: str) -> dict[str, Any]:
        barrier = ctx.Barrier(2)
        rq: Any = ctx.Queue()
        procs = [
            ctx.Process(
                target=_dual_peak_worker,
                args=(d, str(file_map[d]), mode, seq_mib, barrier, rq),
                name=f"ssk_dual_{mode}_{d}",
            )
            for d in drives[:2]
        ]
        t0 = time.perf_counter()
        for p in procs:
            p.start()
        worker_results = _collect_worker_results(procs, rq, timeout_s=max(300.0, seq_mib * 2.0))
        wall_elapsed = max(time.perf_counter() - t0, 1e-9)

        per_bay: dict[str, Any] = {}
        errors: list[str] = []
        agg_mb_s = 0.0
        total_mib = 0.0
        for item in worker_results:
            bay_key = f"{item['drive']}:"
            if item["ok"] and isinstance(item["result"], dict):
                per_bay[bay_key] = item["result"]
                agg_mb_s += float(item["result"]["mb_s"])
                total_mib += float(item["result"]["mib"])
            else:
                per_bay[bay_key] = {"error": item.get("error")}
                errors.append(f"{bay_key} {item.get('error')}")

        return {
            "mode": mode,
            "per_bay": per_bay,
            "aggregate_mb_s": round(agg_mb_s, 2),
            "wall_elapsed_s": round(wall_elapsed, 4),
            "wall_aggregate_mb_s": round(total_mib / wall_elapsed, 2),
            "errors": errors,
        }

    try:
        dual_write = _run_mode("write")
        dual_read = _run_mode("read")
    finally:
        for path in file_map.values():
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass

    cdi_after = sample_cdi(cdi_exe=cdi_exe, cdi_txt=cdi_txt, target_drives=target_drives)
    return {
        "seq_write": dual_write,
        "seq_read": dual_read,
        "cdi_after": cdi_after,
    }


def _run_dual_stress_phase(
    drives: list[str],
    stress_s: int,
    cooldown_s: int,
    sample_interval_s: int,
    cdi_exe: str,
    cdi_txt: str,
    target_drives: set[str],
) -> dict[str, Any]:
    """Run sustained concurrent dual-bay 512 MiB write/read loops with periodic CDI telemetry."""
    ctx = multiprocessing.get_context("spawn")
    file_map = {d: _bench_dir_for_drive(d) / "dual_stress.bin" for d in drives[:2]}
    barrier = ctx.Barrier(2)
    stop_event = ctx.Event()
    rq: Any = ctx.Queue()

    procs = [
        ctx.Process(
            target=_dual_stress_worker,
            args=(d, str(file_map[d]), STRESS_PASS_MIB, barrier, stop_event, rq),
            name=f"ssk_stress_{d}",
        )
        for d in drives[:2]
    ]

    thermal_samples: list[dict[str, Any]] = []
    t_start = time.monotonic()
    stress_end = t_start + stress_s

    try:
        for p in procs:
            p.start()

        next_sample = t_start + max(1, sample_interval_s)
        while True:
            now = time.monotonic()
            if now >= stress_end:
                break
            if now >= next_sample:
                sample = sample_cdi(
                    cdi_exe=cdi_exe,
                    cdi_txt=cdi_txt,
                    target_drives=target_drives,
                )
                sample["elapsed_s"] = round(time.monotonic() - t_start, 2)
                sample["phase"] = "stress"
                thermal_samples.append(sample)
                while next_sample <= time.monotonic():
                    next_sample += max(1, sample_interval_s)
            sleep_for = min(1.0, max(0.05, min(stress_end, next_sample) - time.monotonic()))
            time.sleep(sleep_for)

        stop_event.set()
        worker_results = _collect_worker_results(procs, rq, timeout_s=180.0)
    finally:
        stop_event.set()
        for p in procs:
            if p.is_alive():
                p.join(timeout=10.0)
                if p.is_alive():
                    p.terminate()
                    p.join(timeout=5.0)
        for path in file_map.values():
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass

    end_sample = sample_cdi(cdi_exe=cdi_exe, cdi_txt=cdi_txt, target_drives=target_drives)
    end_sample["elapsed_s"] = round(time.monotonic() - t_start, 2)
    end_sample["phase"] = "stress_end"
    thermal_samples.append(end_sample)

    if cooldown_s > 0:
        time.sleep(cooldown_s)

    cooldown_sample = sample_cdi(cdi_exe=cdi_exe, cdi_txt=cdi_txt, target_drives=target_drives)
    cooldown_sample["elapsed_s"] = round(time.monotonic() - t_start, 2)
    cooldown_sample["phase"] = "post_cooldown"
    thermal_samples.append(cooldown_sample)

    per_bay: dict[str, Any] = {}
    for item in worker_results:
        per_bay[f"{item['drive']}:"] = item

    return {
        "stress_s": stress_s,
        "cooldown_s": cooldown_s,
        "sample_interval_s": sample_interval_s,
        "pass_mib": STRESS_PASS_MIB,
        "per_bay": per_bay,
        "thermal_samples": thermal_samples,
    }


def _extract_peak_temps(samples: list[dict[str, Any]]) -> dict[str, dict[str, int | None]]:
    """Compute per-drive peak composite/sensor temperatures across CDI samples."""
    peaks: dict[str, dict[str, int | None]] = {}
    for sample in samples:
        for drv in sample.get("drives", []):
            key = drv.get("drive_letter") or drv.get("serial_number") or drv.get("model") or "unknown"
            rec = peaks.setdefault(
                key,
                {
                    "max_temperature_c": None,
                    "max_sensor1_c": None,
                    "max_sensor2_c": None,
                },
            )
            for src_key, dst_key in (
                ("temperature_c", "max_temperature_c"),
                ("nvme_sensor1_c", "max_sensor1_c"),
                ("nvme_sensor2_c", "max_sensor2_c"),
            ):
                val = drv.get(src_key)
                if isinstance(val, int):
                    prev = rec[dst_key]
                    if prev is None or val > prev:
                        rec[dst_key] = val
    return peaks


def run_windows_benchmark(
    drives: list[str],
    seq_mib: int = DEFAULT_SEQ_MIB,
    rand_mib: int = DEFAULT_RAND_MIB,
    rand_ops: int = DEFAULT_RAND_OPS,
    stress_s: int = DEFAULT_STRESS_S,
    cooldown_s: int = DEFAULT_COOLDOWN_S,
    sample_interval_s: int = DEFAULT_SAMPLE_INTERVAL_S,
    out_path: Path = DEFAULT_OUT_PATH,
    cdi_exe: str = DEFAULT_CDI_EXE,
    cdi_txt: str = DEFAULT_CDI_TXT,
) -> dict[str, Any]:
    """Execute the full SSK DK204 real-hardware Windows benchmark sequence."""
    if sys.platform != "win32":
        raise RuntimeError("run_windows_benchmark() requires Windows.")
    if len(drives) < 2:
        raise ValueError(
            f"Dual-bay benchmark requires 2 drive letters (e.g. G,F); got {drives!r}."
        )

    needed_bytes = max(MIN_FREE_BYTES, (max(seq_mib, rand_mib, STRESS_PASS_MIB) + 512) * BYTES_PER_MIB)
    preconditions = verify_drive_preconditions(drives, min_free_bytes=needed_bytes)
    target_drive_set = {f"{d}:" for d in drives}

    run_start_utc = datetime.now(timezone.utc)
    run_start_iso = run_start_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    pre_window_iso = (run_start_utc - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

    disk_probe = probe_windows_disks()
    pre_events = query_system_events(pre_window_iso)
    cdi_baseline = sample_cdi(cdi_exe=cdi_exe, cdi_txt=cdi_txt, target_drives=target_drive_set)

    single_bay_results: dict[str, Any] = {}
    dual_peak_results: dict[str, Any] | None = None
    dual_stress_results: dict[str, Any] | None = None
    cleanup_results: dict[str, Any] = {}

    try:
        for d in drives:
            bench_dir = _bench_dir_for_drive(d)
            if not _is_safe_bench_dir(bench_dir, d):
                raise RuntimeError(f"Unsafe benchmark directory refused: {bench_dir}")
            bench_dir.mkdir(parents=True, exist_ok=True)

        # Phase 1 & 2: Single-bay benchmarks (drives[0] then drives[1])
        for d in drives[:2]:
            single_bay_results[f"{d}:"] = _run_single_bay_phase(
                drive=d,
                seq_mib=seq_mib,
                rand_mib=rand_mib,
                rand_ops=rand_ops,
                cdi_exe=cdi_exe,
                cdi_txt=cdi_txt,
                target_drives=target_drive_set,
            )

        # Phase 3: Simultaneous dual-bay peak throughput
        dual_peak_results = _run_dual_peak_phase(
            drives=drives[:2],
            seq_mib=seq_mib,
            cdi_exe=cdi_exe,
            cdi_txt=cdi_txt,
            target_drives=target_drive_set,
        )

        # Phase 4: Sustained dual-bay thermal & stability stress + cooldown
        dual_stress_results = _run_dual_stress_phase(
            drives=drives[:2],
            stress_s=stress_s,
            cooldown_s=cooldown_s,
            sample_interval_s=sample_interval_s,
            cdi_exe=cdi_exe,
            cdi_txt=cdi_txt,
            target_drives=target_drive_set,
        )
    finally:
        for d in drives:
            cleanup_results[f"{d}:"] = cleanup_bench_dir(d)

    post_events = query_system_events(run_start_iso)

    all_cdi_samples: list[dict[str, Any]] = [cdi_baseline]
    for sb in single_bay_results.values():
        if isinstance(sb.get("cdi_after"), dict):
            all_cdi_samples.append(sb["cdi_after"])
    if dual_peak_results and isinstance(dual_peak_results.get("cdi_after"), dict):
        all_cdi_samples.append(dual_peak_results["cdi_after"])
    if dual_stress_results:
        all_cdi_samples.extend(dual_stress_results.get("thermal_samples", []))

    peak_temps = _extract_peak_temps(all_cdi_samples)

    report: dict[str, Any] = {
        "device": "ssk-dk204",
        "title": "SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station",
        "label": "REAL HARDWARE",
        "config": {
            "drives": [f"{d}:" for d in drives],
            "seq_mib": seq_mib,
            "rand_mib": rand_mib,
            "rand_ops": rand_ops,
            "stress_s": stress_s,
            "cooldown_s": cooldown_s,
            "sample_interval_s": sample_interval_s,
            "stress_pass_mib": STRESS_PASS_MIB,
        },
        "environment": collect_environment(),
        "provenance": collect_provenance(),
        "run_start_utc": run_start_iso,
        "run_end_utc": _utc_now_iso(),
        "preconditions": preconditions,
        "hardware_probe": disk_probe,
        "cdi_baseline": cdi_baseline,
        "single_bay": single_bay_results,
        "dual_peak": dual_peak_results,
        "dual_stress": dual_stress_results,
        "peak_temperatures": peak_temps,
        "events": {
            "pre_run_last_1h": pre_events,
            "during_run": post_events,
        },
        "cleanup": {
            "all_removed": all(item.get("removed") is True for item in cleanup_results.values()),
            "drives": cleanup_results,
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _summarize_report(report: dict[str, Any], out_path: Path) -> dict[str, Any]:
    """Build a concise stdout summary of the completed benchmark run."""
    single_summary: dict[str, Any] = {}
    for drv, res in (report.get("single_bay") or {}).items():
        single_summary[drv] = {
            "seq_write_mb_s": res["seq_write"]["mb_s"],
            "seq_read_mb_s": res["seq_read"]["mb_s"],
            "rand_4k_read_iops": res["rand_4k_read"]["iops"],
            "rand_4k_read_p95_ms": res["rand_4k_read"]["p95_ms"],
            "rand_4k_write_iops": res["rand_4k_write"]["iops"],
            "rand_4k_write_p95_ms": res["rand_4k_write"]["p95_ms"],
        }

    dual_peak = report.get("dual_peak") or {}
    dual_stress = report.get("dual_stress") or {}
    stress_summary = {
        drv: {
            "passes": info.get("passes_completed"),
            "avg_write_mb_s": info.get("avg_write_mb_s"),
            "avg_read_mb_s": info.get("avg_read_mb_s"),
            "errors": info.get("errors"),
        }
        for drv, info in (dual_stress.get("per_bay") or {}).items()
    }
    during_events = (report.get("events") or {}).get("during_run") or {}

    return {
        "out_path": str(out_path),
        "single_bay": single_summary,
        "dual_peak_write_agg_mb_s": (dual_peak.get("seq_write") or {}).get("aggregate_mb_s"),
        "dual_peak_read_agg_mb_s": (dual_peak.get("seq_read") or {}).get("aggregate_mb_s"),
        "dual_stress": stress_summary,
        "peak_temperatures": report.get("peak_temperatures"),
        "event_log_during_run": {
            "errors": during_events.get("errors"),
            "warnings": during_events.get("warnings"),
            "total_count": during_events.get("total_count"),
        },
        "cleanup_all_removed": (report.get("cleanup") or {}).get("all_removed"),
    }


# ---------------------------------------------------------------------------
# Self-test mode (--selftest)
# ---------------------------------------------------------------------------

_SELFTEST_CDI_SAMPLE = """----------------------------------------------------------------------------
CrystalDiskInfo 9.4.4 (C) 2008-2024 hiyohiyo
                                Crystal Dew World: https://crystalmark.info/
----------------------------------------------------------------------------

    OS : Windows 11 Pro 23H2 [10.0 Build 22631] (x64)
  Date : 2026/12/06 23:10:00

-- Disk List ---------------------------------------------------------------
 (01) Samsung SSD 980 PRO 1TB : 1000.2 GB [0/0/0, sq] - nv
 (02) WD_BLACK SN770 1TB : 1000.2 GB [1/0/0, sq] - nv
 (03) Kingston SNV2S1000G : 1000.2 GB [2/0/0, sq] - nv

----------------------------------------------------------------------------
 (01) Samsung SSD 980 PRO 1TB
----------------------------------------------------------------------------
           Model : Samsung SSD 980 PRO 1TB
        Firmware : 5B2QGXA7
   Serial Number : S5GXNX0R000001A
       Interface : NVM Express
   Major Version : NVM Express 1.3
  Power On Hours : 2410 hours
      Host Reads : 18200 GB
     Host Writes : 9450 GB
     Temperature : 36 C (96 F)
   Health Status : Good (99 %)
    Drive Letter : C:

-- SMART_NVME --------------------------------------------------------------
     +0 +1 +2 +3 +4 +5 +6 +7 +8 +9 +A +B +C +D +E +F
000: 00 35 01 63 0A 00 00 00 00 00 00 00 00 00 00 00
0C0: 00 00 00 00 00 00 00 00 35 01 3A 01 00 00 00 00

----------------------------------------------------------------------------
 (02) WD_BLACK SN770 1TB
----------------------------------------------------------------------------
           Model : WD_BLACK SN770 1TB
        Firmware : 731120WD
   Serial Number : 23140A801122
       Interface : UASP (NVM Express)
   Major Version : NVM Express 1.4
  Power On Hours : 412 hours
      Host Reads : 2048 GB
     Host Writes : 1536 GB
     Temperature : 41 C (105 F)
   Health Status : Good (100 %)
    Drive Letter : G:

-- S.M.A.R.T. --------------------------------------------------------------
ID RawValues(6) Attribute Name
01 000000000000 Critical Warning
02 00000000013A Composite Temperature

-- SMART_NVME --------------------------------------------------------------
     +0 +1 +2 +3 +4 +5 +6 +7 +8 +9 +A +B +C +D +E +F
000: 00 3A 01 64 0A 00 00 00 00 00 00 00 00 00 00 00
0C0: 00 00 00 00 00 00 00 00 38 01 3F 01 00 00 00 00

----------------------------------------------------------------------------
 (03) Kingston SNV2S1000G
----------------------------------------------------------------------------
           Model : Kingston SNV2S1000G
        Firmware : ELFK0S.6
   Serial Number : 50026B7686009999
       Interface : UASP (NVM Express)
        Standard : NVM Express 1.4
  Power On Hours : 88 hours
      Host Reads : 512 GB
     Host Writes : 384 GB
     Temperature : 38 C (100 F)
   Health Status : Good (100 %)
    Drive Letter : F:

-- SMART_NVME --------------------------------------------------------------
     +0 +1 +2 +3 +4 +5 +6 +7 +8 +9 +A +B +C +D +E +F
000: 00 37 01 64 0A 00 00 00 00 00 00 00 00 00 00 00
0C0: 00 00 00 00 00 00 00 00 37 01 00 00 00 00 00 00
"""


def run_selftest() -> int:
    """Verify CDI parsing, percentile math, safety guards, and VirtualAlloc/VirtualFree."""
    checks: dict[str, Any] = {}

    # 1. CDI parser verification (must exclude internal C: and extract G:/F: + NVMe sensors)
    parsed = parse_cdi_text(_SELFTEST_CDI_SAMPLE, target_drives={"G:", "F:"})
    assert len(parsed) == 2, f"Expected 2 drives (G:, F:), got {len(parsed)}"

    drv_g, drv_f = parsed[0], parsed[1]
    assert drv_g["model"] == "WD_BLACK SN770 1TB"
    assert drv_g["firmware"] == "731120WD"
    assert drv_g["serial_number"] == "23140A801122"
    assert drv_g["interface"] == "UASP (NVM Express)"
    assert drv_g["standard"] == "NVM Express 1.4"
    assert drv_g["temperature_c"] == 41
    assert drv_g["health_status"] == "Good (100 %)"
    assert drv_g["power_on_hours"] == 412
    assert drv_g["host_reads_gb"] == 2048.0
    assert drv_g["host_writes_gb"] == 1536.0
    assert drv_g["drive_letter"] == "G:"
    # 0x0138 = 312 K -> 39 C; 0x013F = 319 K -> 46 C
    assert drv_g["nvme_sensor1_k"] == 312 and drv_g["nvme_sensor1_c"] == 39
    assert drv_g["nvme_sensor2_k"] == 319 and drv_g["nvme_sensor2_c"] == 46

    assert drv_f["model"] == "Kingston SNV2S1000G"
    assert drv_f["drive_letter"] == "F:"
    assert drv_f["temperature_c"] == 38
    # 0x0137 = 311 K -> 38 C; 0x0000 = 0 K -> None
    assert drv_f["nvme_sensor1_k"] == 311 and drv_f["nvme_sensor1_c"] == 38
    assert drv_f["nvme_sensor2_k"] == 0 and drv_f["nvme_sensor2_c"] is None
    checks["cdi_parser"] = "pass"

    # 2. Percentile & latency summary verification
    assert _percentile([], 50.0) == 0.0
    assert _percentile([7.25], 95.0) == 7.25
    sample_vals = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert _percentile(sample_vals, 50.0) == 3.0
    assert _percentile(sample_vals, 95.0) == 4.8
    summary = _latency_summary(sample_vals)
    assert summary == {"p50_ms": 3.0, "p95_ms": 4.8, "max_ms": 5.0}
    checks["percentile_helper"] = "pass"

    # 3. Drive parsing & safety guard verification
    assert parse_drive_letters("g:, f:\\") == ["G", "F"]
    assert _is_safe_bench_dir(_bench_dir_for_drive("G"), "G") is True
    assert _is_safe_bench_dir(Path(r"G:\Users"), "G") is False
    try:
        parse_drive_letters(r"\\.\PhysicalDrive1")
        raise AssertionError("Raw physical drive path should have been rejected")
    except ValueError:
        pass
    checks["safety_guards"] = "pass"

    # 4. VirtualAlloc / VirtualFree verification without touching G: or F:
    if sys.platform == "win32":
        test_size = BYTES_PER_MIB
        payload = _deterministic_incompressible_bytes(test_size, seed=42)
        with _virtual_alloc_buffer(test_size) as ptr:
            assert ptr != 0 and (ptr % BLOCK_4K) == 0, (
                f"VirtualAlloc returned non-4K-aligned address: {ptr:#x}"
            )
            ctypes.memmove(ptr, payload, test_size)
            roundtrip = ctypes.string_at(ptr, test_size)
            assert roundtrip == payload, "VirtualAlloc buffer round-trip mismatch"
        checks["virtual_alloc_free"] = "pass"
    else:
        checks["virtual_alloc_free"] = "skipped (non-Windows platform)"

    print(
        json.dumps(
            {
                "selftest": "pass",
                "platform": sys.platform,
                "checks": checks,
            },
            indent=2,
        )
    )
    return 0


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for ``python -m dev.ssk_bench``."""
    parser = argparse.ArgumentParser(
        prog="python -m dev.ssk_bench",
        description=(
            "Safe, non-destructive Windows unbuffered benchmark and thermal telemetry "
            "runner for the SSK DK204 Dual-Bay M.2 NVMe / SATA Docking Station."
        ),
    )
    parser.add_argument(
        "--drives",
        type=str,
        default=DEFAULT_DRIVES,
        help=f"Comma-separated drive letters for the two dock bays (default: {DEFAULT_DRIVES}).",
    )
    parser.add_argument(
        "--seq-mib",
        type=int,
        default=DEFAULT_SEQ_MIB,
        help=f"Sequential test size in MiB (default: {DEFAULT_SEQ_MIB}).",
    )
    parser.add_argument(
        "--rand-mib",
        type=int,
        default=DEFAULT_RAND_MIB,
        help=f"Random 4 KiB working-set file size in MiB (default: {DEFAULT_RAND_MIB}).",
    )
    parser.add_argument(
        "--rand-ops",
        type=int,
        default=DEFAULT_RAND_OPS,
        help=f"Number of 4 KiB random read/write operations (default: {DEFAULT_RAND_OPS}).",
    )
    parser.add_argument(
        "--stress-s",
        type=int,
        default=DEFAULT_STRESS_S,
        help=f"Sustained dual-bay stress duration in seconds (default: {DEFAULT_STRESS_S}).",
    )
    parser.add_argument(
        "--cooldown-s",
        type=int,
        default=DEFAULT_COOLDOWN_S,
        help=f"Post-stress cooldown duration in seconds before final CDI read (default: {DEFAULT_COOLDOWN_S}).",
    )
    parser.add_argument(
        "--sample-interval-s",
        type=int,
        default=DEFAULT_SAMPLE_INTERVAL_S,
        help=f"CrystalDiskInfo sampling interval during stress in seconds (default: {DEFAULT_SAMPLE_INTERVAL_S}).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help=f"Output JSON report path (default: {DEFAULT_OUT_PATH}).",
    )
    parser.add_argument(
        "--cdi-exe",
        type=str,
        default=DEFAULT_CDI_EXE,
        help=f"Path to CrystalDiskInfo DiskInfo64.exe (default: {DEFAULT_CDI_EXE}).",
    )
    parser.add_argument(
        "--cdi-txt",
        type=str,
        default=DEFAULT_CDI_TXT,
        help=f"Path to CrystalDiskInfo DiskInfo.txt (default: {DEFAULT_CDI_TXT}).",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="Run offline parser, math, safety-guard, and VirtualAlloc self-tests without touching drives.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    for flag_name, value in (
        ("--seq-mib", args.seq_mib),
        ("--rand-mib", args.rand_mib),
        ("--rand-ops", args.rand_ops),
        ("--stress-s", args.stress_s),
        ("--sample-interval-s", args.sample_interval_s),
    ):
        if value < 1:
            parser.error(f"{flag_name} must be >= 1")
    if args.cooldown_s < 0:
        parser.error("--cooldown-s must be >= 0")

    try:
        drives = parse_drive_letters(args.drives)
    except ValueError as exc:
        parser.error(str(exc))

    report = run_windows_benchmark(
        drives=drives,
        seq_mib=args.seq_mib,
        rand_mib=args.rand_mib,
        rand_ops=args.rand_ops,
        stress_s=args.stress_s,
        cooldown_s=args.cooldown_s,
        sample_interval_s=args.sample_interval_s,
        out_path=args.out,
        cdi_exe=args.cdi_exe,
        cdi_txt=args.cdi_txt,
    )
    print(json.dumps(_summarize_report(report, args.out), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
