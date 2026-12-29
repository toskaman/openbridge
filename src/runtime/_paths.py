"""Resolve package data files in both git clones and non-editable wheel installs.

In a git clone (`src`), files live at the repository root (`config/`, `docs/schemas/`).
In a non-editable wheel (`openbridge`), copies are bundled under `_bundled/` inside the
top-level package and located via `importlib.resources`. The copies of the files listed in
`setup.py` (READMEs, tutorials, replay) are made when the wheel is built, so they cannot drift.
"""
import importlib.resources
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1]


def top_package():
    """Return the active top-level package name ('src' in a clone, 'openbridge' in a wheel)."""
    return (__package__ or 'src').split('.')[0]


def source_root():
    """The checkout (or demo-edition app folder) this code runs from, None for a non-editable wheel.

    The package folder is called `src` there and in an editable install; in a wheel it is
    `site-packages/openbridge`, whose parent holds other projects' files, never OpenBridge's.
    """
    return PACKAGE_DIR.parent if PACKAGE_DIR.name == 'src' else None


def resolve_data(rel_path, repo_root=None):
    """Return ``repo_root / rel_path`` when it exists, else the package's ``_bundled`` copy."""
    rel = str(rel_path).replace('\\', '/').lstrip('/')
    parts = [p for p in rel.split('/') if p]
    if repo_root is not None and not (source_root() is None and Path(repo_root) == PACKAGE_DIR.parent):
        candidate = Path(repo_root).joinpath(*parts)
        if candidate.exists():
            return candidate
    return Path(str(importlib.resources.files(top_package()).joinpath('_bundled', *parts)))
