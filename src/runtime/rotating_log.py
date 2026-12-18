"""Bounded rotating log file for the long-running server process.

The server mostly ``print``s instead of logging, and the installed launchers
run it in a console nobody watches. ``install_rotating_log`` attaches a
``RotatingFileHandler`` (default 10 MB x 5 backups = 50 MB on disk, hard cap)
to the root logger and tees ``sys.stdout``/``sys.stderr`` into it, so prints
and tracebacks land in ``<private root>/logs/openbridge.log`` while still
showing on the console.

Opt-out and tuning (environment):
- ``OPENBRIDGE_LOG=0`` (or off/false/no): install nothing.
- ``OPENBRIDGE_LOG_FILE=<path>``: log file elsewhere.
- ``OPENBRIDGE_LOG_MAX_BYTES``, ``OPENBRIDGE_LOG_BACKUPS``: positive ints;
  anything invalid falls back to the defaults.
Installing twice is a no-op; ``uninstall_rotating_log`` restores the streams.
"""
from __future__ import annotations

import io
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_BACKUPS = 5

_STATE = {"handler": None, "stdout": None, "stderr": None, "path": None}


def configure_rotating_log(path, max_bytes=DEFAULT_MAX_BYTES, backup_count=DEFAULT_BACKUPS, logger=None):
    """Attach one rotating file handler for ``path`` to ``logger`` (root by default)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(str(path), maxBytes=int(max_bytes), backupCount=int(backup_count),
                                  encoding="utf-8", delay=False)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler._openbridge_rotating = True
    target = logger if logger is not None else logging.getLogger()
    if target.getEffectiveLevel() > logging.INFO:
        target.setLevel(logging.INFO)
    target.addHandler(handler)
    return handler


class _TeeStream(io.TextIOBase):
    """Write to the real stream and mirror complete lines into the logger."""

    def __init__(self, underlying, logger, level):
        self._underlying = underlying
        self._logger = logger
        self._level = level
        self._buffer = ""
        self._lock = threading.Lock()

    @property
    def encoding(self):
        return getattr(self._underlying, "encoding", "utf-8")

    def writable(self):
        return True

    def isatty(self):
        isatty = getattr(self._underlying, "isatty", None)
        return bool(isatty()) if callable(isatty) else False

    def _emit(self, text):
        self._logger.log(self._level, "%s", text.rstrip("\r\n"))

    def write(self, text):
        if not isinstance(text, str):
            text = str(text)
        try:
            self._underlying.write(text)
        except Exception:
            pass
        with self._lock:
            self._buffer += text
            while "\n" in self._buffer:
                line, self._buffer = self._buffer.split("\n", 1)
                self._emit(line)
        return len(text)

    def flush(self):
        with self._lock:
            if self._buffer.strip():
                self._emit(self._buffer)
            self._buffer = ""
        for handler in self._logger.handlers:
            handler.flush()
        try:
            self._underlying.flush()
        except Exception:
            pass


def _positive_int(value, default):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _default_root(root):
    if root is not None:
        return Path(root)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "OpenBridge"


def install_rotating_log(root=None, environ=None):
    """Install the tee + rotating handler once; return the handler or None when disabled."""
    env = os.environ if environ is None else environ
    if str(env.get("OPENBRIDGE_LOG", "")).strip().lower() in ("0", "off", "false", "no"):
        return None
    if _STATE["handler"] is not None:
        return _STATE["handler"]
    configured = env.get("OPENBRIDGE_LOG_FILE")
    path = Path(configured) if configured else _default_root(root) / "logs" / "openbridge.log"
    max_bytes = _positive_int(env.get("OPENBRIDGE_LOG_MAX_BYTES"), DEFAULT_MAX_BYTES)
    backups = _positive_int(env.get("OPENBRIDGE_LOG_BACKUPS"), DEFAULT_BACKUPS)
    handler = configure_rotating_log(path, max_bytes=max_bytes, backup_count=backups)
    logger = logging.getLogger()
    _STATE.update(handler=handler, stdout=sys.stdout, stderr=sys.stderr, path=path)
    sys.stdout = _TeeStream(sys.stdout, logger, logging.INFO)
    sys.stderr = _TeeStream(sys.stderr, logger, logging.ERROR)
    return handler


def uninstall_rotating_log():
    """Undo ``install_rotating_log``: restore streams, detach and close the handler."""
    handler = _STATE.get("handler")
    if handler is None:
        return False
    sys.stdout = _STATE["stdout"]
    sys.stderr = _STATE["stderr"]
    root_logger = logging.getLogger()
    root_logger.removeHandler(handler)
    handler.close()
    _STATE.update(handler=None, stdout=None, stderr=None, path=None)
    return True
