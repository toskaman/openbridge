"""Resolve package data files in both git clones and non-editable wheel installs.

In a git clone (`src`), files live at the repository root (`config/`, `docs/schemas/`).
In a non-editable wheel (`openbridge`), fallback copies are bundled under `_bundled/`
inside the top-level package and located via `importlib.resources`.
"""
import importlib.resources
from pathlib import Path


def top_package():
    """Return the active top-level package name ('src' in a clone, 'openbridge' in a wheel)."""
    return (__package__ or 'src').split('.')[0]


def resolve_data(rel_path, repo_root=None):
    """Return ``repo_root / rel_path`` when it exists, else the package's ``_bundled`` copy."""
    rel = str(rel_path).replace('\\', '/').lstrip('/')
    parts = [p for p in rel.split('/') if p]
    if repo_root is not None:
        candidate = Path(repo_root).joinpath(*parts)
        if candidate.exists():
            return candidate
    return Path(str(importlib.resources.files(top_package()).joinpath('_bundled', *parts)))
