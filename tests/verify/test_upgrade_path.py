"""Upgrade path: data written by release v0.6.0 survives into current HEAD.

Checks out the v0.6.0 tag into a temporary ``git worktree``, points both
versions at one shared temporary ``LOCALAPPDATA`` directory (``src.cli``
``private_root()`` reads that env var), lets the old code write its demo
output plus an explicit pending-approval row, then proves the new code
still reads that state: ``version`` reports the current ``src.__version__``,
``pending_load()`` returns the old row, and a freshly booted server answers
``GET /`` and ``GET /api/v2/whats_new?n=3&lang=en``. Old files must still be
present afterwards and byte-identical, unless the new version demonstrably
rewrote one during its own commands, in which case the rewritten file must
still parse as JSON.

Skipped (with a clear reason) unless ``v0.6.0^{commit}`` resolves locally
and differs from HEAD.
"""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
OLD_REF = "v0.6.0"
RUN_TIMEOUT = 120  # hard timeout for every subprocess; cold CI runners need longer
# than 30 s for the old-tree demo generation (30 s timed out on macos-latest).
SERVER_POLL_S = 90
SERVER_STOP_TIMEOUT = 10

PROBE_ID = "upgrade-path-probe"
PROBE_ROWS = {
    PROBE_ID: {
        "id": PROBE_ID,
        "kind": "approval",
        "created": "2026-01-01T00:00:00",
        "preview": {"action": "upgrade-path-probe"},
    }
}


def _git_revparse(spec):
    try:
        proc = subprocess.run(
            ["git", "-C", REPO_ROOT, "rev-parse", spec],
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


OLD_COMMIT = _git_revparse("%s^{commit}" % OLD_REF)
HEAD_COMMIT = _git_revparse("HEAD")
CAN_RUN = bool(OLD_COMMIT) and bool(HEAD_COMMIT) and OLD_COMMIT != HEAD_COMMIT
SKIP_REASON = (
    "upgrade-path test needs local tag %s resolving to a commit that "
    "differs from HEAD (v0.6.0=%r, HEAD=%r); fetch tags to run it"
    % (OLD_REF, OLD_COMMIT, HEAD_COMMIT)
)


def _env_for(tree, data_dir):
    """Subprocess env: shared LOCALAPPDATA, this tree first on PYTHONPATH."""
    env = dict(os.environ)
    env["LOCALAPPDATA"] = data_dir
    prev = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = tree + os.pathsep + prev if prev else tree
    return env


def _run(tree, data_dir, argv, timeout=RUN_TIMEOUT):
    return subprocess.run(
        argv,
        cwd=tree,
        env=_env_for(tree, data_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _snapshot(data_dir):
    """Map of relative POSIX path -> SHA-256 for every file under data_dir."""
    root = Path(data_dir)
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return out


def _current_version():
    """HEAD's src.__version__, read host-side without importing the old tree."""
    text = Path(REPO_ROOT, "src", "__init__.py").read_text(encoding="utf-8")
    match = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", text)
    return match.group(1) if match else None


@unittest.skipUnless(CAN_RUN, SKIP_REASON)
class UpgradePathTest(unittest.TestCase):
    def test_v060_data_survives_into_head(self):
        tmp = tempfile.mkdtemp(prefix="upgrade-path-")
        old_tree = os.path.join(tmp, "old")
        data_dir = os.path.join(tmp, "localappdata")
        os.makedirs(data_dir)
        try:
            add = subprocess.run(
                ["git", "-C", REPO_ROOT, "worktree", "add", old_tree, OLD_REF],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=RUN_TIMEOUT,
            )
            self.assertEqual(
                add.returncode,
                0,
                "git worktree add %s failed: %s %s"
                % (OLD_REF, add.stdout[-1000:], add.stderr[-1000:]),
            )

            # --- old phase: v0.6.0 writes ---------------------------------
            demo = _run(old_tree, data_dir, [sys.executable, "-m", "src.cli", "demo"])
            self.assertEqual(
                demo.returncode,
                0,
                "old demo exit %s\n%s\n%s"
                % (demo.returncode, demo.stdout[-2000:], demo.stderr[-1000:]),
            )
            self.assertIn(
                "DEMO_COMPLETE",
                demo.stdout,
                "old demo output lacked DEMO_COMPLETE:\n%s" % demo.stdout[-2000:],
            )

            save_code = (
                "from src.cli import pending_save; "
                "pending_save(%r); print('SAVED')" % (PROBE_ROWS,)
            )
            saved = _run(old_tree, data_dir, [sys.executable, "-c", save_code])
            self.assertEqual(
                saved.returncode,
                0,
                "old pending_save failed: %s %s"
                % (saved.stdout[-1000:], saved.stderr[-1000:]),
            )

            before = _snapshot(data_dir)
            self.assertTrue(before, "old phase wrote no files under %s" % data_dir)
            self.assertTrue(
                any(rel.endswith("cli_pending.json") for rel in before),
                "old phase did not write cli_pending.json: %s" % sorted(before),
            )

            # --- new phase: HEAD reads ------------------------------------
            version = _current_version()
            self.assertIsNotNone(version, "no __version__ in new src/__init__.py")
            ver = _run(
                REPO_ROOT, data_dir, [sys.executable, "-m", "src.cli", "version"]
            )
            self.assertEqual(
                ver.returncode,
                0,
                "new version exit %s\n%s\n%s"
                % (ver.returncode, ver.stdout[-1000:], ver.stderr[-1000:]),
            )
            self.assertIn(
                version,
                ver.stdout,
                "new version output lacks %s:\n%s" % (version, ver.stdout[-1000:]),
            )

            load_code = (
                "from src.cli import pending_load; "
                "import json; print(json.dumps(pending_load(), sort_keys=True))"
            )
            loaded = _run(REPO_ROOT, data_dir, [sys.executable, "-c", load_code])
            self.assertEqual(
                loaded.returncode,
                0,
                "new pending_load failed: %s %s"
                % (loaded.stdout[-1000:], loaded.stderr[-1000:]),
            )
            rows = json.loads(loaded.stdout.strip().splitlines()[-1])
            self.assertIn(PROBE_ID, rows, "new code lost the old pending row: %r" % (rows,))
            self.assertEqual(
                rows[PROBE_ID]["preview"]["action"],
                "upgrade-path-probe",
                "new code read a different pending row: %r" % (rows[PROBE_ID],),
            )

            self._boot_new_server(data_dir)

            loaded = _run(REPO_ROOT, data_dir, [sys.executable, "-c", load_code])
            self.assertEqual(
                loaded.returncode,
                0,
                "post-boot pending_load failed: %s %s"
                % (loaded.stdout[-1000:], loaded.stderr[-1000:]),
            )
            rows_after = json.loads(loaded.stdout.strip().splitlines()[-1])
            self.assertIn(
                PROBE_ID,
                rows_after,
                "server boot dropped the old pending row: %r" % (rows_after,),
            )

            # --- old data must survive the new phase ----------------------
            after = _snapshot(data_dir)
            missing = sorted(set(before) - set(after))
            self.assertEqual(
                missing, [], "new phase deleted old files: %s" % missing
            )
            rewritten = []
            for rel, old_hash in sorted(before.items()):
                if after.get(rel) == old_hash:
                    continue
                rewritten.append(rel)
                raw = Path(data_dir, rel).read_bytes()
                try:
                    json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as exc:
                    self.fail(
                        "new version rewrote %s and it no longer parses "
                        "as JSON: %s" % (rel, exc)
                    )
            if rewritten:
                print(
                    "upgrade-path: new version rewrote (still valid JSON): %s"
                    % ", ".join(rewritten)
                )
        finally:
            if os.path.isdir(old_tree):
                subprocess.run(
                    ["git", "-C", REPO_ROOT, "worktree", "remove", "--force", old_tree],
                    capture_output=True,
                    text=True,
                    timeout=RUN_TIMEOUT,
                )
            shutil.rmtree(tmp, ignore_errors=True)

    def _boot_new_server(self, data_dir):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        finally:
            sock.close()

        host = "127.0.0.1:%d" % port
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def get(path):
            req = urllib.request.Request(
                "http://%s%s" % (host, path), headers={"Host": host}
            )
            return opener.open(req, timeout=5)

        # --no-crowpanel-bridge keeps the default LAN bridge port (18799)
        # out of this test; the HTTP contract under test is unchanged.
        env = _env_for(REPO_ROOT, data_dir)
        env["PYTHONUNBUFFERED"] = "1"
        log = tempfile.TemporaryFile()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "src.server",
                "--port",
                str(port),
                "--no-crowpanel-bridge",
            ],
            cwd=REPO_ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.time() + SERVER_POLL_S
            last_error = None
            up = False
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    with get("/") as resp:
                        resp.read()
                        self.assertEqual(resp.status, 200)
                        up = True
                        break
                except (OSError, urllib.error.URLError) as exc:
                    last_error = exc
                    time.sleep(0.5)
            if not up:
                exit_code = proc.poll()
                proc.terminate()
                try:
                    proc.wait(timeout=SERVER_STOP_TIMEOUT)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=SERVER_STOP_TIMEOUT)
                log.seek(0)
                tail = log.read().decode("utf-8", errors="replace")[-2000:]
                self.fail(
                    "new server did not answer GET / within %ss "
                    "(last error: %r, exit: %r)\n%s"
                    % (SERVER_POLL_S, last_error, exit_code, tail)
                )

            with get("/api/v2/whats_new?n=3&lang=en") as resp:
                self.assertEqual(resp.status, 200)
                doc = json.loads(resp.read().decode("utf-8"))
            # HEAD returns {"lang": ..., "entries": [...]}; accept the
            # entries list inside that object (or a bare list).
            entries = doc.get("entries") if isinstance(doc, dict) else doc
            self.assertIsInstance(entries, list, "whats_new payload: %r" % (doc,))
            self.assertEqual(
                len(entries), 3, "whats_new?n=3 returned %d entries" % len(entries)
            )
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.communicate(timeout=SERVER_STOP_TIMEOUT)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate(timeout=SERVER_STOP_TIMEOUT)
            log.close()


if __name__ == "__main__":
    unittest.main()
