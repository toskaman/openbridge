"""One-file backup and restore of the owner's OpenBridge state.

``build_backup`` packs the top-level state JSON files of the private root
(%LOCALAPPDATA%/OpenBridge on Windows, ~/.local/share/OpenBridge elsewhere:
``relays.json``, ``pc_full_control.json``, ``adb_known.json`` and friends)
into a single zip with a manifest holding the SHA-256 of every entry.
``restore_backup`` verifies the manifest and every hash before writing,
snapshots the current state under ``backups/pre-restore-<stamp>/`` and rolls
back to that snapshot if any write fails.

Secrets are never exported: files whose names look secret-shaped (vault,
token, psk, credential, password, ``*.key`` — including the local vault key
file) are excluded and listed as excluded in the manifest. Anything kept in
the OS vault therefore stays on the original machine; after a restore on a
new machine, vault-backed pairings may need to be made again. SQLite journals
(history, not configuration) are likewise left out.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePath

FORMAT = "openbridge-config-backup"
FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
_SECRET_MARKERS = ("vault", "secret", "token", "psk", "credential", "password", ".key")


class BackupError(Exception):
    """A backup failed; ``code`` is stable for CLI/API callers."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def is_secret_name(name):
    lowered = str(name).lower()
    return any(marker in lowered for marker in _SECRET_MARKERS)


def _safe_name(name):
    return (bool(name) and name not in (".", "..") and "/" not in name and "\\" not in name
            and ":" not in name and not PurePath(name).is_absolute()
            and PurePath(name).name == name)


def select_state_files(root):
    """Top-level state JSON files of ``root`` -> (included paths, excluded dicts)."""
    root = Path(root)
    included, excluded = [], []
    if not root.is_dir():
        return included, excluded
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            excluded.append({"name": entry.name, "reason": "symlink (never followed)"})
        elif entry.is_dir():
            excluded.append({"name": entry.name, "reason": "directory (only top-level state JSON is backed up)"})
        elif is_secret_name(entry.name):
            excluded.append({"name": entry.name, "reason": "secret-named file (never exported)"})
        elif entry.suffix.lower() != ".json":
            excluded.append({"name": entry.name, "reason": "not a state JSON file"})
        else:
            included.append(entry)
    return included, excluded


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def build_backup(root, out_path):
    """Write a backup zip of ``root`` to ``out_path``; return the manifest."""
    from src import __version__
    root = Path(root)
    out_path = Path(out_path)
    files, blobs = [], {}
    for path in select_state_files(root)[0]:
        data = path.read_bytes()
        blobs[path.name] = data
        files.append({"name": path.name, "sha256": _sha256(data), "size": len(data)})
    _, excluded = select_state_files(root)
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "openbridge_version": __version__,
        "files": files,
        "excluded": excluded,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_name(out_path.name + ".tmp-" + str(os.getpid()))
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(MANIFEST_NAME, json.dumps(manifest, indent=1, sort_keys=True))
            for entry in files:
                zf.writestr(entry["name"], blobs[entry["name"]])
        os.replace(tmp, out_path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return manifest


def inspect_backup(zip_path):
    """Verify a backup zip end to end; return its manifest or raise BackupError."""
    zip_path = Path(zip_path)
    if not zip_path.is_file():
        raise BackupError("BACKUP_NOT_FOUND", "backup file not found: %s" % zip_path)
    try:
        zf = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise BackupError("BACKUP_INVALID", "not a readable zip backup: %s (%s)" % (zip_path, exc))
    with zf:
        names = zf.namelist()
        if MANIFEST_NAME not in names:
            raise BackupError("BACKUP_INVALID", "backup has no manifest.json")
        try:
            manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, KeyError) as exc:
            raise BackupError("BACKUP_INVALID", "manifest.json is not valid JSON: %s" % exc)
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise BackupError("BACKUP_UNSUPPORTED", "not an OpenBridge config backup (format mismatch)")
        version = manifest.get("format_version")
        if isinstance(version, bool) or not isinstance(version, int) or not 1 <= version <= FORMAT_VERSION:
            raise BackupError("BACKUP_UNSUPPORTED", "unsupported backup format_version: %r" % (version,))
        files = manifest.get("files")
        if not isinstance(files, list):
            raise BackupError("BACKUP_INVALID", "manifest files must be a list")
        declared = []
        for entry in files:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                raise BackupError("BACKUP_INVALID", "manifest entry without a file name: %r" % (entry,))
            name = entry["name"]
            if not _safe_name(name) or is_secret_name(name):
                raise BackupError("BACKUP_UNSAFE_NAME", "unsafe file name in backup: %r" % name)
            if name in declared:
                raise BackupError("BACKUP_INVALID", "duplicate file in backup manifest: %s" % name)
            declared.append(name)
        present = [n for n in names if n != MANIFEST_NAME]
        for name in declared:
            if name not in present:
                raise BackupError("BACKUP_INVALID", "manifest lists %s but the zip does not contain it" % name)
        for name in present:
            if name not in declared:
                raise BackupError("BACKUP_UNLISTED_FILE", "zip contains %s which the manifest does not list" % name)
        for entry in files:
            data = zf.read(entry["name"])
            if len(data) != entry.get("size") or _sha256(data) != entry.get("sha256"):
                raise BackupError("BACKUP_HASH_MISMATCH",
                                  "content of %s does not match its manifest SHA-256" % entry["name"])
    return manifest


def restore_backup(zip_path, root):
    """Restore a verified backup into ``root``, snapshotting current state first.

    On any write failure the pre-restore snapshot is put back and files that
    did not exist before are removed, then BackupError is raised.
    """
    manifest = inspect_backup(zip_path)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    names = [entry["name"] for entry in manifest["files"]]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safety = root / "backups" / ("pre-restore-" + stamp)
    counter = 2
    while safety.exists():
        safety = root / "backups" / ("pre-restore-%s-%d" % (stamp, counter))
        counter += 1
    safety.mkdir(parents=True)
    existed = set()
    for name in names:
        target = root / name
        if target.is_file():
            shutil.copy2(target, safety / name)
            existed.add(name)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for name in names:
                tmp = root / (name + ".restore-tmp-" + str(os.getpid()))
                try:
                    tmp.write_bytes(zf.read(name))
                    os.replace(tmp, root / name)
                finally:
                    tmp.unlink(missing_ok=True)
    except Exception as exc:
        for name in names:
            target = root / name
            if name in existed:
                shutil.copy2(safety / name, target)
            else:
                target.unlink(missing_ok=True)
        raise BackupError("BACKUP_RESTORE_FAILED",
                          "restore failed mid-write and was rolled back: %s" % exc) from exc
    return {"restored": names, "overwritten": sorted(existed), "safety_snapshot": str(safety)}
