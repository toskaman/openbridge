"""Cross-platform, pure-stdlib process supervisor for Zigbee2MQTT and generic commands.

Supports two modes:
- ``z2m``: Parses Zigbee2MQTT's ``configuration.yaml`` for ``serial.port``,
  waits for the serial adapter to become ready (detecting CP210x COM-port
  mismatches without mutating config), and supervises the Node.js process.
- ``exec``: Supervises any arbitrary command passed after ``--`` (e.g.,
  ``motion_light.py``).
"""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Callable, Sequence
import ctypes
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading
import time
from types import FrameType
from typing import Any, TextIO

try:
    from device_monitor import append_event
except Exception:
    try:
        from scripts_w6.device_monitor import append_event
    except Exception:
        append_event = lambda *args, **kwargs: None  # type: ignore[assignment]  # noqa: E731


def _emit_event(
    event: str,
    category: str,
    device: str,
    device_id: str,
    target: str = "",
    reason: str = "",
    *,
    prev_state: str | None = None,
    downtime_s: float | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Emit a structured connectivity/supervisor event without ever raising."""
    try:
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
        )
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def default_lock_path(name: str) -> Path:
    """Return the platform-appropriate default lock file path."""
    if os.name == "nt":
        return Path(r"C:\ProgramData\OpenBridge\locks") / f"{name}.lock"
    return Path(f"/tmp/openbridge-{name}.lock")


@dataclass
class SupervisorConfig:
    """Runtime configuration for the OpenBridge process supervisor."""

    mode: str = "z2m"
    name: str = "z2m"
    z2m_dir: Path = Path(r"C:\Zigbee2MQTT")
    config_path: Path = Path(r"C:\Zigbee2MQTT\data\configuration.yaml")
    node_exe: str = r"C:\Program Files\nodejs\node.exe"
    log_file: Path = Path(r"C:\ProgramData\OpenBridge\logs\z2m.log")
    lock_file: Path | None = None
    max_log_bytes: int = 5 * 1024 * 1024
    log_backups: int = 5
    base_backoff_s: float = 2.0
    max_backoff_s: float = 60.0
    healthy_uptime_s: float = 120.0
    ash_cooldown_s: float = 5.0
    once: bool = False
    check: bool = False
    exec_cmd: tuple[str, ...] = ()

    def resolved_lock_file(self) -> Path:
        """Return the explicit lock_file or the platform default."""
        if self.lock_file is not None:
            return self.lock_file
        return default_lock_path(self.name)


# ---------------------------------------------------------------------------
# Single-instance advisory/mandatory file lock
# ---------------------------------------------------------------------------


def _lock_fd_nonblocking(fd: int) -> None:
    """Acquire an exclusive non-blocking lock on byte 0 of ``fd``."""
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_fd(fd: int) -> None:
    """Release the lock held on ``fd``."""
    if os.name == "nt":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


class SingleInstanceLock:
    """Cross-platform non-blocking single-instance lock context manager.

    Uses ``msvcrt.locking`` on Windows and ``fcntl.flock`` on POSIX without
    truncating an already-locked file.
    """

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = Path(lock_path)
        self.acquired: bool = False
        self._fd: int | None = None

    def acquire(self) -> bool:
        """Attempt to acquire the lock without blocking."""
        if self.acquired:
            return True

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(str(self.lock_path), flags, 0o600)
        try:
            _lock_fd_nonblocking(fd)
        except OSError:
            try:
                os.close(fd)
            except OSError:
                pass
            self.acquired = False
            self._fd = None
            return False

        self._fd = fd
        self.acquired = True
        try:
            payload = f"{os.getpid()}\n".encode("ascii")
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
            os.ftruncate(fd, len(payload))
        except OSError:
            # Lock is held even if writing PID metadata fails.
            pass
        return True

    def release(self) -> None:
        """Release the lock and close the underlying file descriptor."""
        fd = self._fd
        was_acquired = self.acquired
        self._fd = None
        self.acquired = False

        if fd is None:
            return

        if was_acquired:
            try:
                _unlock_fd(fd)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass

    def __enter__(self) -> SingleInstanceLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        self.release()

    def __bool__(self) -> bool:
        return self.acquired


def is_lock_held(lock_path: Path) -> bool:
    """Return True if another handle currently holds the lock on ``lock_path``."""
    path = Path(lock_path)
    if not path.exists():
        return False

    flags = os.O_RDWR | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(str(path), flags)
    except FileNotFoundError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False

    try:
        try:
            _lock_fd_nonblocking(fd)
        except OSError:
            return True
        try:
            _unlock_fd(fd)
        except OSError:
            pass
        return False
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Rotating log writer
# ---------------------------------------------------------------------------


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RotatingLogWriter:
    """Thread-safe UTF-8 line writer with size-based ``.1``..``.N`` rotation.

    Exclusively owns the log file handle and handles Windows ``PermissionError``
    during ``os.replace`` by warning once and deferring rotation.
    """

    def __init__(
        self,
        log_path: Path,
        max_bytes: int = 5 * 1024 * 1024,
        backups: int = 5,
    ) -> None:
        self.log_path = Path(log_path)
        self.max_bytes = max_bytes
        self.backups = max(0, backups)
        self._lock = threading.Lock()
        self._fh: TextIO | None = None
        self._size: int = 0
        self._rotation_deferred: bool = False
        self._rotation_warned: bool = False
        self._open_locked()

    def _open_locked(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.log_path, "a", encoding="utf-8", errors="replace")
        try:
            self._size = self.log_path.stat().st_size
        except OSError:
            self._size = 0

    def _close_locked(self) -> None:
        if self._fh is not None:
            try:
                self._fh.flush()
            except OSError:
                pass
            try:
                self._fh.close()
            except OSError:
                pass
            self._fh = None

    def _rotate_locked(self) -> None:
        self._close_locked()
        try:
            if self.backups > 0:
                oldest = Path(f"{self.log_path}.{self.backups}")
                if oldest.exists():
                    os.remove(oldest)
                for idx in range(self.backups - 1, 0, -1):
                    src = Path(f"{self.log_path}.{idx}")
                    dst = Path(f"{self.log_path}.{idx + 1}")
                    if src.exists():
                        os.replace(src, dst)
                if self.log_path.exists():
                    os.replace(self.log_path, Path(f"{self.log_path}.1"))
            else:
                if self.log_path.exists():
                    os.remove(self.log_path)
        except PermissionError as exc:
            self._rotation_deferred = True
            if not self._rotation_warned:
                self._rotation_warned = True
                print(
                    f"[{_utc_timestamp()}] ROTATION_DEFERRED path={self.log_path} error={exc}",
                    file=sys.stderr,
                    flush=True,
                )
            self._open_locked()
            return

        self._rotation_deferred = False
        self._rotation_warned = False
        self._open_locked()

    def write_line(self, line: str) -> None:
        """Write a single UTF-8 line, flushing immediately and rotating if needed."""
        text = line if line.endswith("\n") else f"{line}\n"
        encoded_len = len(text.encode("utf-8", errors="replace"))

        with self._lock:
            if self._fh is None:
                self._open_locked()
            assert self._fh is not None
            self._fh.write(text)
            self._fh.flush()
            self._size += encoded_len

            if self.max_bytes > 0 and self._size >= self.max_bytes:
                self._rotate_locked()

    def write_supervisor_event(self, message: str) -> None:
        """Write a timestamped supervisor-originated log line."""
        self.write_line(f"[{_utc_timestamp()}] [supervisor] {message}")

    def close(self) -> None:
        """Flush and close the underlying log handle."""
        with self._lock:
            self._close_locked()

    def __enter__(self) -> RotatingLogWriter:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Backoff state machine
# ---------------------------------------------------------------------------


@dataclass
class BackoffState:
    """Exponential restart backoff with healthy-uptime reset."""

    base_s: float = 2.0
    max_s: float = 60.0
    healthy_uptime_s: float = 120.0
    failures: int = 0

    def record_exit(self, uptime_s: float, min_delay_s: float = 0.0) -> float:
        """Update failure count from child uptime and compute next restart delay."""
        if uptime_s >= self.healthy_uptime_s:
            self.failures = 0
        else:
            self.failures += 1

        exp_delay = self.base_s * (2 ** max(0, self.failures - 1))
        capped = min(self.max_s, exp_delay)
        return float(max(min_delay_s, capped))


# ---------------------------------------------------------------------------
# Minimal YAML serial.port scanner
# ---------------------------------------------------------------------------


def _strip_yaml_scalar(raw: str) -> str:
    """Extract an unquoted/quoted YAML scalar and strip inline comments."""
    val = raw.strip()
    if not val:
        return ""

    quote = val[0]
    if quote in ("'", '"'):
        chars: list[str] = []
        i = 1
        n = len(val)
        while i < n:
            ch = val[i]
            if quote == '"' and ch == "\\" and i + 1 < n:
                chars.append(val[i + 1])
                i += 2
                continue
            if quote == "'" and ch == "'" and i + 1 < n and val[i + 1] == "'":
                chars.append("'")
                i += 2
                continue
            if ch == quote:
                return "".join(chars).strip()
            chars.append(ch)
            i += 1
        # Unclosed quote: fall back to stripped content without leading quote.
        return "".join(chars).strip()

    # Unquoted scalar: remove inline `#` comment.
    comment_idx = val.find("#")
    if comment_idx != -1:
        val = val[:comment_idx]
    return val.strip()


def parse_z2m_serial_port(config_path: Path) -> str | None:
    """Read ``serial.port`` from a Zigbee2MQTT ``configuration.yaml`` file."""
    path = Path(config_path)
    try:
        content = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None

    in_serial = False
    serial_indent = 0
    child_indent: int | None = None

    for raw_line in content.splitlines():
        line = raw_line.rstrip("\r\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        expanded = line.expandtabs(2)
        indent = len(expanded) - len(expanded.lstrip(" "))

        if not in_serial:
            if indent == 0 and stripped.startswith("serial:"):
                rest = stripped[len("serial:") :].strip()
                if not rest or rest.startswith("#"):
                    in_serial = True
                    serial_indent = indent
                    child_indent = None
            continue

        # Already inside top-level `serial:` block.
        if indent <= serial_indent:
            in_serial = False
            child_indent = None
            if indent == 0 and stripped.startswith("serial:"):
                rest = stripped[len("serial:") :].strip()
                if not rest or rest.startswith("#"):
                    in_serial = True
                    serial_indent = indent
            continue

        if child_indent is None:
            child_indent = indent

        if indent != child_indent:
            continue

        if ":" not in stripped:
            continue

        key, raw_val = stripped.split(":", 1)
        if key.strip() == "port":
            port = _strip_yaml_scalar(raw_val)
            if not port or port.lower() in ("null", "~"):
                return None
            return port

    return None


# ---------------------------------------------------------------------------
# Serial port discovery & probing
# ---------------------------------------------------------------------------


def list_serial_ports() -> list[str]:
    """List active serial port names (Windows ``SERIALCOMM``; empty on POSIX)."""
    if os.name != "nt":
        return []

    try:
        import winreg
    except ImportError:
        return []

    ports: set[str] = set()
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DEVICEMAP\SERIALCOMM",
        ) as key:
            idx = 0
            while True:
                try:
                    _name, value, _val_type = winreg.EnumValue(key, idx)
                except OSError:
                    break
                if isinstance(value, str) and value.strip():
                    ports.add(value.strip())
                idx += 1
    except OSError:
        return []

    return sorted(ports)


def detect_cp210x_ports(vid: str = "10C4", pid: str = "EA60") -> list[str]:
    """Detect active Silicon Labs CP210x COM ports via Windows registry."""
    if os.name != "nt":
        return []

    try:
        import winreg
    except ImportError:
        return []

    active_ports = list_serial_ports()
    active_by_upper = {p.upper(): p for p in active_ports}
    if not active_by_upper:
        return []

    usb_key_path = rf"SYSTEM\CurrentControlSet\Enum\USB\VID_{vid.upper()}&PID_{pid.upper()}"
    matched: set[str] = set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, usb_key_path) as usb_key:
            idx = 0
            while True:
                try:
                    instance = winreg.EnumKey(usb_key, idx)
                except OSError:
                    break
                idx += 1
                dp_path = rf"{usb_key_path}\{instance}\Device Parameters"
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, dp_path) as dp_key:
                        port_name, _ = winreg.QueryValueEx(dp_key, "PortName")
                        if isinstance(port_name, str):
                            norm = port_name.strip().upper()
                            if norm in active_by_upper:
                                matched.add(active_by_upper[norm])
                except OSError:
                    continue
    except OSError:
        return []

    return sorted(matched)


def probe_serial_port(port: str) -> str:
    """Probe serial port readiness: returns ``'READY'``, ``'MISSING'``, or ``'BUSY'``."""
    if not port:
        return "MISSING"

    if os.name != "nt":
        return "READY" if os.path.exists(port) else "MISSING"

    generic_read = 0x80000000
    generic_write = 0x40000000
    open_existing = 3
    invalid_handle_value = ctypes.c_void_p(-1).value

    error_file_not_found = 2
    error_path_not_found = 3
    error_access_denied = 5
    error_sharing_violation = 32

    device_path = port if port.startswith("\\\\.\\") else f"\\\\.\\{port}"

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    handle = kernel32.CreateFileW(
        device_path,
        generic_read | generic_write,
        0,
        None,
        open_existing,
        0,
        None,
    )

    if handle and handle != invalid_handle_value:
        kernel32.CloseHandle(handle)
        return "READY"

    err = ctypes.get_last_error()
    if err in (error_access_denied, error_sharing_violation):
        return "BUSY"
    if err in (error_file_not_found, error_path_not_found):
        return "MISSING"
    return "MISSING"


def wait_for_serial_port(
    expected_port: str,
    stop_event: threading.Event,
    log_fn: Callable[[str], None],
    *,
    list_ports_fn: Callable[[], list[str]] = list_serial_ports,
    detect_cp210x_fn: Callable[[], list[str]] = detect_cp210x_ports,
    probe_fn: Callable[[str], str] = probe_serial_port,
    sleep_fn: Callable[[float], None] | None = None,
    heartbeat_s: float = 60.0,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> bool:
    """Wait until ``expected_port`` probes ``READY`` or ``stop_event`` is set.

    Uses stepped delays (2s -> 5s -> 10s), logs only on state transitions and
    60s heartbeats, and surfaces ``COM_PORT_MISMATCH`` without modifying config.
    """
    step_delays = (2.0, 5.0, 10.0)
    step_idx = 0
    last_state: tuple[Any, ...] | None = None
    last_log_ts: float = 0.0
    down_since: float | None = None

    while not stop_event.is_set():
        status = probe_fn(expected_port)
        if status == "READY":
            if last_state is not None:
                log_fn(f"SERIAL_READY port={expected_port}")
                downtime_s: float | None = None
                if down_since is not None:
                    try:
                        downtime_s = round(max(0.0, monotonic_fn() - down_since), 2)
                    except Exception:
                        downtime_s = None
                _emit_event(
                    "USB_RECONNECTED",
                    "usb",
                    "zigbee_coordinator",
                    expected_port,
                    target=expected_port,
                    reason="serial_ready",
                    prev_state=str(last_state[0]),
                    downtime_s=downtime_s,
                )
            return True

        ev_details: dict[str, Any] | None = None
        if status == "BUSY":
            state_key: tuple[Any, ...] = ("BUSY", expected_port)
            message = f"SERIAL_BUSY port={expected_port}"
            ev_name = "USB_DISCONNECTED"
            ev_reason = "serial_busy"
        else:
            detected = detect_cp210x_fn()
            other_ports = [p for p in detected if p.upper() != expected_port.upper()]
            if other_ports:
                detected_csv = ",".join(other_ports)
                state_key = ("MISMATCH", expected_port, detected_csv)
                message = f"COM_PORT_MISMATCH expected={expected_port} detected={detected_csv}"
                ev_name = "USB_RENUMBERED"
                ev_reason = "com_port_mismatch"
                ev_details = {"detected_ports": list(other_ports)}
            else:
                available = list_ports_fn()
                avail_csv = ",".join(available) if available else "none"
                state_key = ("MISSING", expected_port, avail_csv)
                message = f"SERIAL_MISSING port={expected_port} available={avail_csv}"
                ev_name = "USB_DISCONNECTED"
                ev_reason = "serial_missing"
                ev_details = {"available_ports": list(available)}

        now = monotonic_fn()
        if down_since is None:
            down_since = now
        prev_kind = last_state[0] if last_state is not None else None
        if state_key != last_state or (now - last_log_ts) >= heartbeat_s:
            log_fn(message)
            if state_key[0] != prev_kind or (state_key[0] == "MISMATCH" and state_key != last_state):
                _emit_event(
                    ev_name,
                    "usb",
                    "zigbee_coordinator",
                    expected_port,
                    target=expected_port,
                    reason=ev_reason,
                    prev_state=str(prev_kind) if prev_kind is not None else None,
                    details=ev_details,
                )
            last_state = state_key
            last_log_ts = now

        delay = step_delays[min(step_idx, len(step_delays) - 1)]
        step_idx += 1

        if sleep_fn is not None:
            sleep_fn(delay)
        else:
            if stop_event.wait(delay):
                return False

    return False


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------


_ASH_SIGNATURES = (
    "ash_ncp_fatal_error",
    "reset_watchdog",
    "adapter disconnected",
)

_SERIAL_SIGNATURES = (
    "error while opening serialport",
    "cannot open",
    "permission denied",
    "access is denied",
    "file not found",
    "eacces",
    "enoent",
)


def classify_failure(
    exit_code: int,
    tail_lines: Sequence[str],
    ash_cooldown_s: float = 5.0,
) -> tuple[str, float]:
    """Classify a child exit from its exit code and trailing log lines."""
    joined = "\n".join(tail_lines).lower()

    if any(sig in joined for sig in _ASH_SIGNATURES):
        return ("ASH_NCP_FATAL_ERROR", float(ash_cooldown_s))

    if any(sig in joined for sig in _SERIAL_SIGNATURES) or (
        "serial" in joined and "open" in joined
    ):
        return ("SERIAL_ERROR", 0.0)

    if exit_code == 0:
        return ("CLEAN_EXIT", 0.0)

    return (f"EXIT_{exit_code}", 0.0)


# ---------------------------------------------------------------------------
# Windows Job Object helper (kill child tree on supervisor death)
# ---------------------------------------------------------------------------


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_uint64),
        ("WriteOperationCount", ctypes.c_uint64),
        ("OtherOperationCount", ctypes.c_uint64),
        ("ReadTransferCount", ctypes.c_uint64),
        ("WriteTransferCount", ctypes.c_uint64),
        ("OtherTransferCount", ctypes.c_uint64),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def _attach_kill_on_job_close(proc: Any) -> int | None:
    """Attach a Windows Job Object with KILL_ON_JOB_CLOSE to ``proc``.

    Returns the Job Object handle on success, or ``None`` on POSIX / failure.
    Never raises.
    """
    if os.name != "nt" or not isinstance(proc, subprocess.Popen):
        return None

    job_object_extended_limit_information = 9
    job_object_limit_kill_on_job_close = 0x00002000
    process_set_quota = 0x0100
    process_terminate = 0x0001

    job_handle: int | None = None
    proc_handle: int | None = None
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.SetInformationJobObject.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        kernel32.SetInformationJobObject.restype = ctypes.c_int
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int

        job_handle = kernel32.CreateJobObjectW(None, None)
        if not job_handle:
            return None

        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = job_object_limit_kill_on_job_close
        ok = kernel32.SetInformationJobObject(
            job_handle,
            job_object_extended_limit_information,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(job_handle)
            return None

        proc_handle = kernel32.OpenProcess(
            process_set_quota | process_terminate,
            0,
            int(proc.pid),
        )
        if not proc_handle:
            kernel32.CloseHandle(job_handle)
            return None

        assigned = kernel32.AssignProcessToJobObject(job_handle, proc_handle)
        kernel32.CloseHandle(proc_handle)
        proc_handle = None

        if not assigned:
            kernel32.CloseHandle(job_handle)
            return None

        return int(job_handle)
    except Exception:
        if proc_handle:
            _close_job_handle(proc_handle)
        if job_handle:
            _close_job_handle(job_handle)
        return None


def _close_job_handle(handle: int | None) -> None:
    """Close a Windows handle safely (no-op on POSIX or None)."""
    if os.name != "nt" or not handle:
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        kernel32.CloseHandle(handle)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Managed child process
# ---------------------------------------------------------------------------


def build_child_command(cfg: SupervisorConfig) -> tuple[list[str], Path | None, dict[str, str]]:
    """Build ``(cmd, cwd, env)`` for ``z2m`` or ``exec`` mode."""
    env = os.environ.copy()
    if not env.get("PYTHONUTF8"):
        env["PYTHONUTF8"] = "1"
    if not env.get("PYTHONIOENCODING"):
        env["PYTHONIOENCODING"] = "utf-8"
    if cfg.mode == "z2m":
        env["ZIGBEE2MQTT_DATA"] = str(cfg.config_path.parent)
        cmd = [cfg.node_exe, str(cfg.z2m_dir / "index.js")]
        cwd: Path | None = cfg.z2m_dir
    else:
        cmd = list(cfg.exec_cmd)
        cwd = None
    return cmd, cwd, env


class ManagedProcess:
    """Spawns a supervised child, streams combined output to log, and manages teardown."""

    def __init__(
        self,
        cfg: SupervisorConfig,
        log_writer: RotatingLogWriter,
        *,
        popen_fn: Callable[..., Any] = subprocess.Popen,
    ) -> None:
        self.cfg = cfg
        self.log_writer = log_writer
        self._tail: deque[str] = deque(maxlen=50)
        self._tail_lock = threading.Lock()
        self._job_handle: int | None = None
        self._cleaned_up: bool = False

        cmd, cwd, env = build_child_command(cfg)
        self.cmd = cmd

        popen_kwargs: dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "env": env,
        }
        if cwd is not None:
            popen_kwargs["cwd"] = str(cwd)

        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        else:
            popen_kwargs["start_new_session"] = True

        self.proc = popen_fn(cmd, **popen_kwargs)
        self._job_handle = _attach_kill_on_job_close(self.proc)

        self._reader_thread = threading.Thread(
            target=self._drain_output,
            name=f"log-drain-{cfg.name}",
            daemon=True,
        )
        self._reader_thread.start()

    def _drain_output(self) -> None:
        stream = getattr(self.proc, "stdout", None)
        if stream is None:
            return
        try:
            for line in stream:
                cleaned = line.rstrip("\r\n")
                with self._tail_lock:
                    self._tail.append(cleaned)
                self.log_writer.write_line(cleaned)
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    @property
    def pid(self) -> int:
        return int(getattr(self.proc, "pid", 0))

    @property
    def returncode(self) -> int | None:
        return getattr(self.proc, "returncode", None)

    def poll(self) -> int | None:
        return self.proc.poll()

    def tail_lines(self) -> list[str]:
        with self._tail_lock:
            return list(self._tail)

    def terminate(self, timeout_s: float = 10.0) -> int | None:
        """Gracefully terminate the child process group, escalating to force-kill."""
        if self.proc.poll() is not None:
            self.cleanup()
            return self.proc.returncode

        is_real_popen = isinstance(self.proc, subprocess.Popen)

        if os.name == "nt":
            try:
                ctrl_break = getattr(signal, "CTRL_BREAK_EVENT", None)
                if ctrl_break is not None:
                    self.proc.send_signal(ctrl_break)
                else:
                    self.proc.terminate()
            except (OSError, ValueError):
                try:
                    self.proc.terminate()
                except OSError:
                    pass

            try:
                self.proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                if is_real_popen:
                    subprocess.run(
                        ["taskkill", "/PID", str(self.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                    )
                else:
                    self.proc.kill()
                try:
                    self.proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    pass
        else:
            try:
                if is_real_popen:
                    os.killpg(self.pid, signal.SIGTERM)
                else:
                    self.proc.terminate()
            except OSError:
                try:
                    self.proc.terminate()
                except OSError:
                    pass

            try:
                self.proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                try:
                    if is_real_popen:
                        os.killpg(self.pid, signal.SIGKILL)
                    else:
                        self.proc.kill()
                except OSError:
                    try:
                        self.proc.kill()
                    except OSError:
                        pass
                try:
                    self.proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    pass

        self.cleanup()
        return self.proc.returncode

    def cleanup(self) -> None:
        """Join output reader thread and close Windows Job Object handle."""
        if self._cleaned_up:
            return
        self._cleaned_up = True

        if self._reader_thread.is_alive():
            self._reader_thread.join(timeout=2.0)

        if self._job_handle is not None:
            handle = self._job_handle
            self._job_handle = None
            _close_job_handle(handle)


# ---------------------------------------------------------------------------
# Supervisor loop & health check
# ---------------------------------------------------------------------------


def _exe_exists(exe: str) -> bool:
    if not exe:
        return False
    p = Path(exe)
    if p.is_file():
        return True
    return shutil.which(exe) is not None


def run_check(
    cfg: SupervisorConfig,
    *,
    list_ports_fn: Callable[[], list[str]] = list_serial_ports,
    detect_cp210x_fn: Callable[[], list[str]] = detect_cp210x_ports,
    probe_fn: Callable[[str], str] = probe_serial_port,
) -> int:
    """Run read-only readiness check and print a single-line JSON summary."""
    exe = cfg.node_exe if cfg.mode == "z2m" else (cfg.exec_cmd[0] if cfg.exec_cmd else "")
    exe_ok = _exe_exists(exe)
    serial_ports = list_ports_fn()
    cp210x_ports = detect_cp210x_fn()
    lock_path = cfg.resolved_lock_file()
    lock_held = is_lock_held(lock_path)

    configured_port: str | None = None
    port_status = "N/A"

    if cfg.mode == "z2m":
        configured_port = parse_z2m_serial_port(cfg.config_path)
        if configured_port:
            port_status = probe_fn(configured_port)
        else:
            port_status = "UNCONFIGURED"
        ready = exe_ok and configured_port is not None and port_status == "READY"
    else:
        ready = exe_ok

    summary = {
        "mode": cfg.mode,
        "name": cfg.name,
        "ready": ready,
        "exe": exe,
        "exe_ok": exe_ok,
        "serial_port": configured_port,
        "port_status": port_status,
        "serial_ports": serial_ports,
        "cp210x_ports": cp210x_ports,
        "lock_file": str(lock_path),
        "lock_held": lock_held,
    }
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0 if ready else 1


def run_supervisor(
    cfg: SupervisorConfig,
    stop_event: threading.Event | None = None,
    *,
    popen_fn: Callable[..., Any] = subprocess.Popen,
    list_ports_fn: Callable[[], list[str]] = list_serial_ports,
    detect_cp210x_fn: Callable[[], list[str]] = detect_cp210x_ports,
    probe_fn: Callable[[str], str] = probe_serial_port,
    monotonic_fn: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] | None = None,
) -> int:
    """Run the main single-instance supervisor loop."""
    lock_path = cfg.resolved_lock_file()
    lock = SingleInstanceLock(lock_path)
    if not lock.acquire():
        print(
            f"[{_utc_timestamp()}] ALREADY_RUNNING name={cfg.name} lock={lock_path}",
            file=sys.stderr,
            flush=True,
        )
        return 0

    install_signals = (
        stop_event is None and threading.current_thread() is threading.main_thread()
    )
    active_stop = stop_event if stop_event is not None else threading.Event()
    previous_handlers: dict[int, Any] = {}

    if install_signals:
        def _handle_signal(signum: int, _frame: FrameType | None) -> None:
            active_stop.set()

        signal_names = ("SIGINT", "SIGTERM", "SIGBREAK")
        for sig_name in signal_names:
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    previous_handlers[int(sig)] = signal.getsignal(sig)
                    signal.signal(sig, _handle_signal)
                except (OSError, ValueError):
                    pass

    backoff = BackoffState(
        base_s=cfg.base_backoff_s,
        max_s=cfg.max_backoff_s,
        healthy_uptime_s=cfg.healthy_uptime_s,
    )

    try:
        with RotatingLogWriter(
            cfg.log_file,
            max_bytes=cfg.max_log_bytes,
            backups=cfg.log_backups,
        ) as log_writer:
            if cfg.mode == "exec" and not cfg.exec_cmd:
                log_writer.write_supervisor_event("CONFIG_ERROR reason=empty_exec_cmd")
                return 1

            _emit_event(
                "SUPERVISOR_START",
                "supervisor",
                cfg.name,
                cfg.name,
                target=str(cfg.log_file),
                reason="startup",
                details={"mode": cfg.mode, "pid": os.getpid()},
            )

            while not active_stop.is_set():
                if cfg.mode == "z2m":
                    expected_port = parse_z2m_serial_port(cfg.config_path)
                    if expected_port:
                        ready = wait_for_serial_port(
                            expected_port,
                            active_stop,
                            log_writer.write_supervisor_event,
                            list_ports_fn=list_ports_fn,
                            detect_cp210x_fn=detect_cp210x_fn,
                            probe_fn=probe_fn,
                            sleep_fn=sleep_fn,
                            monotonic_fn=monotonic_fn,
                        )
                        if not ready:
                            break

                start_ts = monotonic_fn()
                child: ManagedProcess | None = None
                spawn_error: OSError | None = None
                try:
                    child = ManagedProcess(cfg, log_writer, popen_fn=popen_fn)
                    log_writer.write_supervisor_event(
                        f"CHILD_STARTED name={cfg.name} pid={child.pid} mode={cfg.mode}"
                    )
                    _emit_event(
                        "ONLINE",
                        "service",
                        cfg.name,
                        cfg.name,
                        target=str(cfg.log_file),
                        reason="child_started",
                        details={"pid": child.pid},
                    )
                except OSError as exc:
                    spawn_error = exc
                    log_writer.write_supervisor_event(
                        f"SPAWN_ERROR name={cfg.name} error={exc}"
                    )

                if spawn_error is not None or child is None:
                    exit_code = 127
                    tail: list[str] = [str(spawn_error)] if spawn_error else []
                    uptime = 0.0
                else:
                    try:
                        while child.poll() is None:
                            if active_stop.wait(0.1):
                                log_writer.write_supervisor_event(
                                    f"CHILD_TERMINATING name={cfg.name} pid={child.pid}"
                                )
                                child.terminate(timeout_s=10.0)
                                break
                    finally:
                        child.cleanup()

                    if active_stop.is_set():
                        log_writer.write_supervisor_event(f"SUPERVISOR_STOP name={cfg.name}")
                        _emit_event(
                            "SUPERVISOR_STOP",
                            "supervisor",
                            cfg.name,
                            cfg.name,
                            target=str(cfg.log_file),
                            reason="stop_signal",
                        )
                        return 0

                    uptime = max(0.0, monotonic_fn() - start_ts)
                    exit_code = child.returncode if child.returncode is not None else 1
                    tail = child.tail_lines()

                if active_stop.is_set():
                    log_writer.write_supervisor_event(f"SUPERVISOR_STOP name={cfg.name}")
                    _emit_event(
                        "SUPERVISOR_STOP",
                        "supervisor",
                        cfg.name,
                        cfg.name,
                        target=str(cfg.log_file),
                        reason="stop_signal",
                    )
                    return 0

                if cfg.once:
                    log_writer.write_supervisor_event(
                        f"ONCE_EXIT name={cfg.name} exit_code={exit_code} uptime={uptime:.1f}s"
                    )
                    if exit_code != 0:
                        reason, _ = classify_failure(
                            exit_code,
                            tail,
                            ash_cooldown_s=cfg.ash_cooldown_s,
                        )
                        last_line = next((ln for ln in reversed(tail) if ln.strip()), "")
                        _emit_event(
                            "CRASH",
                            "service",
                            cfg.name,
                            cfg.name,
                            target=str(cfg.log_file),
                            reason=reason,
                            details={
                                "exit_code": exit_code,
                                "uptime_s": round(uptime, 1),
                                "delay_s": 0.0,
                                "tail_last": last_line[:160],
                            },
                        )
                    return exit_code

                reason, min_delay = classify_failure(
                    exit_code,
                    tail,
                    ash_cooldown_s=cfg.ash_cooldown_s,
                )
                delay = backoff.record_exit(uptime, min_delay_s=min_delay)
                log_writer.write_supervisor_event(
                    f"RESTART_SCHEDULED reason={reason} exit_code={exit_code} "
                    f"uptime={uptime:.1f}s delay={delay:.1f}s"
                )
                last_line = next((ln for ln in reversed(tail) if ln.strip()), "")
                _emit_event(
                    "RESTART" if reason == "CLEAN_EXIT" else "CRASH",
                    "service",
                    cfg.name,
                    cfg.name,
                    target=str(cfg.log_file),
                    reason=reason,
                    details={
                        "exit_code": exit_code,
                        "uptime_s": round(uptime, 1),
                        "delay_s": round(delay, 1),
                        "tail_last": last_line[:160],
                    },
                )

                if sleep_fn is not None:
                    sleep_fn(delay)
                else:
                    if active_stop.wait(delay):
                        break

            log_writer.write_supervisor_event(f"SUPERVISOR_STOP name={cfg.name}")
            _emit_event(
                "SUPERVISOR_STOP",
                "supervisor",
                cfg.name,
                cfg.name,
                target=str(cfg.log_file),
                reason="stop_signal",
            )
            return 0
    finally:
        for sig_num, handler in previous_handlers.items():
            try:
                signal.signal(sig_num, handler)
            except (OSError, ValueError):
                pass
        lock.release()


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser for the supervisor."""
    defaults = SupervisorConfig()
    parser = argparse.ArgumentParser(
        prog="z2m_supervisor",
        description="Pure-stdlib process supervisor for Zigbee2MQTT and OpenBridge scripts.",
    )
    parser.add_argument("--mode", choices=("z2m", "exec"), default=defaults.mode)
    parser.add_argument("--name", default=defaults.name)
    parser.add_argument("--z2m-dir", type=Path, default=defaults.z2m_dir)
    parser.add_argument("--config", type=Path, default=defaults.config_path)
    parser.add_argument("--node-exe", default=defaults.node_exe)
    parser.add_argument("--log-file", type=Path, default=defaults.log_file)
    parser.add_argument("--lock-file", type=Path, default=None)
    parser.add_argument("--max-log-bytes", type=int, default=defaults.max_log_bytes)
    parser.add_argument("--log-backups", type=int, default=defaults.log_backups)
    parser.add_argument("--base-backoff", type=float, default=defaults.base_backoff_s)
    parser.add_argument("--max-backoff", type=float, default=defaults.max_backoff_s)
    parser.add_argument("--healthy-uptime", type=float, default=defaults.healthy_uptime_s)
    parser.add_argument("--ash-cooldown", type=float, default=defaults.ash_cooldown_s)
    parser.add_argument("--once", action="store_true", default=False)
    parser.add_argument("--check", action="store_true", default=False)
    parser.add_argument(
        "exec_cmd",
        nargs=argparse.REMAINDER,
        help="Command to supervise in --mode exec (pass after '--').",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and dispatch to ``run_check`` or ``run_supervisor``."""
    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    raw_cmd: list[str] = list(args.exec_cmd)
    if raw_cmd and raw_cmd[0] == "--":
        raw_cmd = raw_cmd[1:]

    cfg = SupervisorConfig(
        mode=args.mode,
        name=args.name,
        z2m_dir=args.z2m_dir,
        config_path=args.config,
        node_exe=args.node_exe,
        log_file=args.log_file,
        lock_file=args.lock_file,
        max_log_bytes=args.max_log_bytes,
        log_backups=args.log_backups,
        base_backoff_s=args.base_backoff,
        max_backoff_s=args.max_backoff,
        healthy_uptime_s=args.healthy_uptime,
        ash_cooldown_s=args.ash_cooldown,
        once=args.once,
        check=args.check,
        exec_cmd=tuple(raw_cmd),
    )

    if cfg.check:
        return run_check(cfg)
    return run_supervisor(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
