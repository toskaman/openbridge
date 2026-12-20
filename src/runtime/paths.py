"""Centralised runtime data directory resolution for OpenBridge."""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR_ENV = 'OPENBRIDGE_DATA_DIR'


def data_dir(default_name: str = 'OpenBridge') -> Path:
    """Return the OpenBridge data directory, honouring OPENBRIDGE_DATA_DIR if set.

    When OPENBRIDGE_DATA_DIR is set and non-empty, it must be an absolute path
    containing no '..' path segments (otherwise ValueError is raised).
    """
    raw = (os.environ.get(DATA_DIR_ENV) or '').strip()
    if raw:
        path = Path(raw)
        segments = raw.replace('\\', '/').split('/')
        if not path.is_absolute() or '..' in path.parts or '..' in segments:
            raise ValueError(
                f"{DATA_DIR_ENV} must be an absolute path without '..' segments"
            )
        return path

    base = (os.environ.get('LOCALAPPDATA') or '').strip()
    if base:
        return Path(base) / default_name
    return Path.home() / '.local/share' / default_name


def is_system_profile(path: Path | None = None) -> bool:
    """Return True when the given path (or default data_dir()) lies under systemprofile."""
    target = data_dir() if path is None else Path(path)
    return 'systemprofile' in str(target).lower()
