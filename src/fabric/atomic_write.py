"""Atomic file writes shared by every persistent store.

Every store writes a temporary file, fsyncs it, then replaces the target, so a crash
mid-write never leaves a truncated file and a completed write survives a power loss.
On Windows the replace is refused (WinError 5) while another process holds the target
open - readers included. The contention is brief, so the replace is retried a bounded
number of times before the error propagates unchanged.
"""
import os
import tempfile
import time
from pathlib import Path


def replace_with_retry(tmp, target, attempts=20, delay_s=0.05):
    """os.replace with bounded retries on transient contention (see module docstring)."""
    for attempt in range(attempts):
        try:
            os.replace(tmp, target)
            return
        except OSError:
            if attempt + 1 >= attempts:
                raise
            time.sleep(delay_s)


def fsync_directory(directory):
    """Fsync a directory so a rename inside it survives a power loss (POSIX only)."""
    if os.name == 'nt':
        return                                  # no stdlib directory fsync on Windows
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(target, data):
    """Write bytes to target durably: temp file here, fsync, replace, directory fsync.

    The temp file is removed on failure; the previous target content stays intact
    unless the replace completed.
    """
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=target.name + '.', suffix='.tmp', dir=str(target.parent))
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(bytes(data))
            handle.flush()
            os.fsync(handle.fileno())
        replace_with_retry(tmp, target)
        fsync_directory(target.parent)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def write_text_atomic(target, text, encoding='utf-8'):
    """write_atomic for text payloads (the JSON stores' usual shape)."""
    write_atomic(target, text.encode(encoding))
