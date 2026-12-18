"""Config backup/restore: round-trip, secret exclusion, tamper and rollback.

The contract under test (docs/MONETISATION.md point 4):
- one zip file holds the private-root state JSON files plus a manifest with
  SHA-256 of every entry;
- secret-named files (vault key, tokens, PSKs) are never included and are
  listed as excluded;
- restore verifies every hash before writing, refuses traversal entries,
  snapshots the current state first, and rolls back on any write failure.
"""
import json
import os
import re
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.runtime import config_backup as cb


def _write(root, name, data):
    text = data if isinstance(data, str) else json.dumps(data)
    (root / name).write_text(text, encoding="utf-8")
    return text


class ConfigBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ob-backup-test-"))
        self.root = self.tmp / "OpenBridge"
        self.root.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _zip(self, entries, manifest):
        path = self.tmp / "crafted.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            for name, data in entries.items():
                zf.writestr(name, data)
        return path

    def test_roundtrip_restores_and_snapshots_current_state(self):
        _write(self.root, "relays.json", {"relay-1": {"key": "ciphertext"}})
        _write(self.root, "pc_full_control.json", {"enabled": True})
        _write(self.root, "adb_known.json", {"serial": "abc"})
        out = self.tmp / "backup.zip"
        manifest = cb.build_backup(self.root, out)
        self.assertEqual([f["name"] for f in manifest["files"]],
                         ["adb_known.json", "pc_full_control.json", "relays.json"])
        self.assertTrue(out.exists())
        # Change live state, then restore.
        changed = _write(self.root, "relays.json", {"relay-1": {"key": "changed"}})
        result = cb.restore_backup(out, self.root)
        self.assertEqual(json.loads((self.root / "relays.json").read_text(encoding="utf-8")),
                         {"relay-1": {"key": "ciphertext"}})
        self.assertEqual(sorted(result["restored"]),
                         ["adb_known.json", "pc_full_control.json", "relays.json"])
        snapshot = Path(result["safety_snapshot"])
        self.assertTrue(snapshot.is_dir())
        self.assertEqual((snapshot / "relays.json").read_text(encoding="utf-8"), changed)

    def test_secret_named_files_are_excluded_and_listed(self):
        _write(self.root, "relays.json", {"ok": 1})
        _write(self.root, ".vault.key", "raw-key-bytes")
        _write(self.root, "api_token.json", {"token": "nope"})
        _write(self.root, "windows-bridge-psk.json", {"psk": "nope"})
        out = self.tmp / "backup.zip"
        manifest = cb.build_backup(self.root, out)
        names = [f["name"] for f in manifest["files"]]
        self.assertEqual(names, ["relays.json"])
        excluded = {e["name"]: e["reason"] for e in manifest["excluded"]}
        self.assertIn(".vault.key", excluded)
        self.assertIn("api_token.json", excluded)
        self.assertIn("windows-bridge-psk.json", excluded)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(sorted(zf.namelist()), ["manifest.json", "relays.json"])

    def test_tampered_entry_is_refused(self):
        _write(self.root, "relays.json", {"ok": 1})
        manifest = cb.build_backup(self.root, self.tmp / "good.zip")
        bad = self._zip({"relays.json": '{"ok": 2}'}, manifest)
        with self.assertRaises(cb.BackupError) as ctx:
            cb.inspect_backup(bad)
        self.assertEqual(ctx.exception.code, "BACKUP_HASH_MISMATCH")

    def test_zip_slip_entry_is_refused(self):
        manifest = {"format": cb.FORMAT, "format_version": cb.FORMAT_VERSION,
                    "files": [{"name": "../evil.json", "sha256": "0" * 64, "size": 2}]}
        bad = self._zip({"../evil.json": "{}"}, manifest)
        with self.assertRaises(cb.BackupError) as ctx:
            cb.inspect_backup(bad)
        self.assertEqual(ctx.exception.code, "BACKUP_UNSAFE_NAME")

    def test_unsupported_format_version_is_refused(self):
        manifest = {"format": cb.FORMAT, "format_version": 999, "files": []}
        bad = self._zip({}, manifest)
        with self.assertRaises(cb.BackupError) as ctx:
            cb.inspect_backup(bad)
        self.assertEqual(ctx.exception.code, "BACKUP_UNSUPPORTED")

    def test_unlisted_extra_file_is_refused(self):
        _write(self.root, "relays.json", {"ok": 1})
        manifest = cb.build_backup(self.root, self.tmp / "good.zip")
        bad = self._zip({"relays.json": '{"ok": 1}', "sneaky.json": "{}"}, manifest)
        with self.assertRaises(cb.BackupError) as ctx:
            cb.inspect_backup(bad)
        self.assertEqual(ctx.exception.code, "BACKUP_UNLISTED_FILE")

    def test_failed_restore_rolls_back(self):
        _write(self.root, "a.json", {"v": "orig-a"})
        _write(self.root, "b.json", {"v": "orig-b"})
        src = self.tmp / "src/OpenBridge"
        src.mkdir(parents=True)
        _write(src, "a.json", {"v": "new-a"})
        _write(src, "b.json", {"v": "new-b"})
        _write(src, "c.json", {"v": "new-c"})
        out = self.tmp / "backup.zip"
        cb.build_backup(src, out)
        real_replace = os.replace
        calls = []

        def flaky_replace(a, b):
            calls.append((a, b))
            if len(calls) == 2:
                raise OSError("injected failure on second write")
            return real_replace(a, b)

        with mock.patch.object(cb.os, "replace", side_effect=flaky_replace):
            with self.assertRaises(cb.BackupError):
                cb.restore_backup(out, self.root)
        self.assertEqual(json.loads((self.root / "a.json").read_text(encoding="utf-8")), {"v": "orig-a"})
        self.assertEqual(json.loads((self.root / "b.json").read_text(encoding="utf-8")), {"v": "orig-b"})
        self.assertFalse((self.root / "c.json").exists())

    def test_missing_or_nonzip_is_refused(self):
        with self.assertRaises(cb.BackupError):
            cb.inspect_backup(self.tmp / "absent.zip")
        junk = self.tmp / "junk.zip"
        junk.write_bytes(b"not a zip")
        with self.assertRaises(cb.BackupError):
            cb.inspect_backup(junk)

    def test_empty_root_exports_and_restores(self):
        out = self.tmp / "empty.zip"
        manifest = cb.build_backup(self.root, out)
        self.assertEqual(manifest["files"], [])
        result = cb.restore_backup(out, self.root)
        self.assertEqual(result["restored"], [])


class CliBackupRestoreTests(unittest.TestCase):
    """The public path: openbridge backup / restore with preview-bound consent."""

    def setUp(self):
        from src import cli
        self.cli = cli
        self.tmp = Path(tempfile.mkdtemp(prefix="ob-cli-backup-"))
        self._old = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = str(self.tmp)
        self.root = self.tmp / "OpenBridge"
        self.root.mkdir(parents=True, exist_ok=True)
        _write(self.root, "relays.json", {"r": 1})

    def tearDown(self):
        if self._old is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cli_backup_then_restore_needs_consent(self):
        out = self.tmp / "cli-backup.zip"
        self.assertEqual(self.cli.main(["backup", "--out", str(out)]), 0)
        self.assertTrue(out.exists())
        _write(self.root, "relays.json", {"r": 2})
        # Without consent: refused, message carries the preview hash.
        with self.assertRaises(self.cli.CliError) as ctx:
            self.cli.cmd_restore(SimpleNamespace(path=str(out), consent=None, yes=False))
        self.assertEqual(ctx.exception.code, "CONSENT_REQUIRED")
        match = re.search(r"--consent ([0-9a-f]{16})", str(ctx.exception))
        manifest = cb.inspect_backup(out)
        import hashlib
        expected_preview = {
            "backup_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "files": sorted(e["name"] for e in manifest["files"]),
            "target_root": str(self.cli.private_root()),
            "created_at": manifest.get("created_at"),
            "from_version": manifest.get("openbridge_version"),
        }
        captured = match.group(1) if match else None
        self.assertEqual(captured, self.cli.preview_hash(expected_preview))
        # --yes must never bypass.
        with self.assertRaises(self.cli.CliError):
            self.cli.cmd_restore(SimpleNamespace(path=str(out), consent=match.group(1), yes=True))
        # With the preview-bound consent: restored.
        data = self.cli.cmd_restore(SimpleNamespace(path=str(out), consent=match.group(1), yes=False))
        self.assertIn("relays.json", data["restored"])
        self.assertEqual(json.loads((self.root / "relays.json").read_text(encoding="utf-8")), {"r": 1})


if __name__ == "__main__":
    unittest.main()
