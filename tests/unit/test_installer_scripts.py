"""The one-command installers: what they download exists, what they refuse, and what the uninstaller leaves alone.

The Linux/macOS script really runs here, against a small web server that stands in for github.com.
"""
import functools
import hashlib
import http.server
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from src import __version__

ROOT = Path(__file__).resolve().parents[2]
SH = (ROOT / 'scripts/install/install.sh').read_text(encoding='utf-8')
PS1 = (ROOT / 'scripts/install/install.ps1').read_text(encoding='utf-8')
RELEASE_YML = (ROOT / '.github/workflows/release-windows.yml').read_text(encoding='utf-8')
INSTALL_YML = (ROOT / '.github/workflows/install.yml').read_text(encoding='utf-8')


def _load(rel):
    spec = importlib.util.spec_from_file_location(Path(rel).stem, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _setup_bundled():
    text = (ROOT / 'setup.py').read_text(encoding='utf-8')
    return eval(re.search(r'^BUNDLED = (\(.*?\))$', text, re.M | re.S).group(1))


class LatestReleaseResolutionTest(unittest.TestCase):
    def test_installers_never_call_the_github_api_for_the_latest_release(self):
        # api.github.com answers 403 to shared runner addresses; the installers
        # follow the web redirect to /releases/latest instead (macos-15, v0.7.0).
        for rel in ('scripts/install/install.sh', 'scripts/install/install.ps1'):
            text = (ROOT / rel).read_text(encoding='utf-8')
            code = '\n'.join(line for line in text.splitlines() if not line.strip().startswith('#'))
            self.assertNotIn('api.github.com', code, rel)
            self.assertIn('releases/latest', code, rel)


class ReleaseAssetsTest(unittest.TestCase):
    """v0.7.0 was published without the archive install.sh had started to ask for: every Linux/macOS install failed."""

    def assets(self):
        return re.search(r'^ASSET="([^"]+)"', SH, re.M).group(1), re.search(r"\$Asset = '([^']+)'", PS1).group(1)

    def test_the_release_workflow_uploads_every_file_the_installers_download(self):
        uploaded = set(re.findall(r'dist/([\w.\-]+)', ' '.join(re.findall(r'gh release upload (.*)', RELEASE_YML))))
        for asset in self.assets():
            self.assertIn(asset, uploaded)
            self.assertIn(asset + '.sha256', uploaded)

    def test_the_source_archive_is_built_by_the_tested_script(self):
        self.assertEqual(_load('scripts/release/build_source.py').ASSET, self.assets()[0])
        self.assertIn('scripts/release/build_source.py', RELEASE_YML)

    def test_the_public_command_check_waits_for_both_downloads(self):
        job = INSTALL_YML[INSTALL_YML.index('public-one-liners:'):]
        for asset in self.assets():
            self.assertIn(asset + '.sha256', job)

    def test_a_companion_release_never_becomes_the_latest_one(self):
        text = (ROOT / '.github/workflows/companion-release.yml').read_text(encoding='utf-8')
        self.assertIn('--latest=false', re.search(r'gh release create .*', text).group())

    def test_files_read_at_run_time_are_in_every_distribution(self):
        docker = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        ignore = (ROOT / '.dockerignore').read_text(encoding='utf-8')
        manifest = (ROOT / 'MANIFEST.in').read_text(encoding='utf-8')
        for path in _setup_bundled():
            base = path.replace('/*.md', '')
            if base != 'README.md':
                self.assertIn(base, manifest, path)
            self.assertIn(base, docker, path)
            self.assertIn('!' + base, ignore, path)
            self.assertIn(base.removeprefix('docs/'), SH, path)


@unittest.skipIf(os.name == 'nt' or not shutil.which('curl') or not shutil.which('git') or not (ROOT / '.git').exists(),
                 'needs sh, curl and a git checkout')
class InstallShTest(unittest.TestCase):
    TAG = 'v' + __version__

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.web = Path(cls.tmp.name).resolve() / 'web'
        cls.repo = cls.web / 'toskaman/openbridge'
        cls.asset = cls.repo / 'releases/download' / cls.TAG
        builder = _load('scripts/release/build_source.py')
        cls.archive, cls.sha, _ = builder.build(__version__, cls.asset)

        class Site(http.server.SimpleHTTPRequestHandler):
            latest = cls.TAG

            def do_GET(self):
                if self.path.endswith('/releases/latest'):
                    self.send_response(302)
                    self.send_header('Location', self.path.replace('/latest', '/tag/' + Site.latest))
                    self.send_header('Content-Length', '0')
                    return self.end_headers()
                if '/releases/tag/' in self.path:
                    self.send_response(200)
                    self.send_header('Content-Length', '2')
                    self.end_headers()
                    return self.wfile.write(b'ok')
                super().do_GET()

            def log_message(self, *_):
                pass
        cls.site = Site
        cls.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Site, directory=str(cls.web)))
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.http.server_close)
        cls.addClassCleanup(cls.http.shutdown)
        # github.com becomes the local site; everything else in the script runs unchanged.
        cls.bin = Path(cls.tmp.name) / 'bin'
        cls.bin.mkdir()
        shim = cls.bin / 'curl'
        shim.write_text('#!/bin/sh\nfor a in "$@"; do shift; case "$a" in https://github.com/*) a="http://127.0.0.1:%d/${a#https://github.com/}";; '
                        'esac; set -- "$@" "$a"; done\nexec %s --noproxy 127.0.0.1 "$@"\n' % (cls.http.server_port, shutil.which('curl')), encoding='utf-8')
        shim.chmod(0o755)
        (cls.bin / 'python3.14').symlink_to(sys.executable)

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name).resolve()
        self.app = self.home / '.local/share/openbridge/app'
        self.data = self.home / '.local/share/OpenBridge'
        self.site.latest = self.TAG

    def sh(self, script, *args, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('OB_', 'OPENBRIDGE_', 'PYTHON'))}
        env.update(HOME=str(self.home), PATH='%s:%s' % (self.bin, os.environ['PATH']), SHELL='/bin/bash', OB_NO_LAUNCH='1',
                   OB_SKIP_DEMO='1', **extra)
        # Piped into sh, as in the README.
        r = subprocess.run(['sh', '-s', '--', *args], input=(ROOT / 'scripts/install' / script).read_text(encoding='utf-8'),
                           env=env, cwd=self.home, capture_output=True, text=True, timeout=180)
        return r.returncode, r.stdout + r.stderr

    def openbridge(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('OB_', 'OPENBRIDGE_', 'PYTHON'))}
        r = subprocess.run([str(self.home / '.local/bin/openbridge'), *args], env=dict(env, HOME=str(self.home)), cwd=self.home,
                           capture_output=True, text=True, timeout=120)
        return r.stdout + r.stderr

    def test_install_from_the_release_then_uninstall(self):
        rc = self.home / '.bashrc'
        rc.write_text('alias a=b\n', encoding='utf-8')
        code, out = self.sh('install.sh')
        self.assertEqual(code, 0, out)
        self.assertIn('SHA-256 verified (%s)' % self.sha, out)
        self.assertIn('version: ' + __version__, self.openbridge('version'))
        self.assertIn('edition: demo', self.openbridge('edition'))
        self.assertIn('.local/bin', rc.read_text(encoding='utf-8'))
        rc.write_text(rc.read_text(encoding='utf-8') + 'alias c=d\n', encoding='utf-8')
        self.data.mkdir(exist_ok=True)
        (self.data / 'relays.json').write_text('{}', encoding='utf-8')
        code, out = self.sh('uninstall.sh')
        self.assertEqual(code, 0, out)
        self.assertFalse(self.app.exists())
        self.assertFalse((self.home / '.local/bin/openbridge').exists())
        self.assertFalse((self.home / '.local/share/applications/openbridge.desktop').exists())
        self.assertEqual(rc.read_text(encoding='utf-8').split(), 'alias a=b alias c=d'.split())
        self.assertTrue((self.data / 'relays.json').exists())

    def test_uninstall_keeps_the_data_when_both_names_are_the_same_folder(self):
        """macOS disks usually ignore case: ~/.local/share/openbridge *is* ~/.local/share/OpenBridge there."""
        self.data.mkdir(parents=True)
        (self.home / '.local/share/openbridge').symlink_to(self.data) if not (self.home / '.local/share/openbridge').exists() else None
        for rel in ('relays.json', 'logs/openbridge.log', 'evidence/demo.json'):
            (self.data / rel).parent.mkdir(exist_ok=True)
            (self.data / rel).write_text('mine', encoding='utf-8')
        code, out = self.sh('install.sh', OB_SOURCE_DIR=str(ROOT))
        self.assertEqual(code, 0, out)
        code, out = self.sh('uninstall.sh')
        self.assertEqual(code, 0, out)
        self.assertFalse((self.data / 'app').exists())
        for rel in ('relays.json', 'logs/openbridge.log', 'evidence/demo.json'):
            self.assertEqual((self.data / rel).read_text(encoding='utf-8'), 'mine', rel)

    def test_uninstall_stops_the_running_server(self):
        code, out = self.sh('install.sh', OB_SOURCE_DIR=str(ROOT))
        self.assertEqual(code, 0, out)
        env = {k: v for k, v in os.environ.items() if not k.startswith(('OB_', 'OPENBRIDGE_', 'PYTHON'))}
        import socket
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        server = subprocess.Popen([str(self.home / '.local/bin/openbridge-server'), '--port', str(port), '--no-auto-discover'],
                                  env=dict(env, HOME=str(self.home), OPENBRIDGE_AIRQUALITY='0'), cwd=self.home,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and server.poll() is None:
                with socket.socket() as s:
                    if s.connect_ex(('127.0.0.1', port)) == 0:
                        break
                time.sleep(0.2)
            self.assertIsNone(server.poll())
            code, out = self.sh('uninstall.sh')
            self.assertEqual(code, 0, out)
            self.assertIn('stopped the running server (pid %d)' % server.pid, out)
            server.wait(timeout=20)
        finally:
            if server.poll() is None:
                server.kill()
            server.wait()

    def test_a_changed_download_is_refused(self):
        good = self.archive.read_bytes()
        self.archive.write_bytes(good + b'x')
        try:
            code, out = self.sh('install.sh')
        finally:
            self.archive.write_bytes(good)
        self.assertNotEqual(code, 0)
        self.assertIn('SHA-256 mismatch', out)
        self.assertFalse(self.app.exists())

    def test_a_release_without_its_files_installs_the_known_release(self):
        self.site.latest = 'v9.9.9'
        known = re.search(r'^KNOWN_TAG="([^"]+)"', SH, re.M).group(1)
        tags = self.repo / 'archive/refs/tags'
        tags.mkdir(parents=True, exist_ok=True)
        archive = tags / (known + '.tar.gz')
        self.addCleanup(lambda: archive.unlink(missing_ok=True))
        # Somebody else's content under the right name: refused.
        shutil.copyfile(self.archive, archive)
        code, out = self.sh('install.sh')
        self.assertNotEqual(code, 0)
        self.assertRegex(out, 'is not the one this installer knows|No such file|could not')
        self.assertFalse(self.app.exists())
        ref = subprocess.run(['git', 'archive', '--format=tar.gz', '--prefix=openbridge-%s/' % known[1:], '-o', str(archive), known],
                             cwd=ROOT, capture_output=True, text=True)
        if ref.returncode:
            self.skipTest('tag %s is not in this clone: the working half of this test needs it' % known)
        code, out = self.sh('install.sh')
        self.assertEqual(code, 0, out)
        self.assertIn('v9.9.9 has no OpenBridge-Source.tar.gz yet', out)
        self.assertIn('content of %s verified' % known, out)
        self.assertIn('version: ' + known[1:], self.openbridge('version'))

    def test_a_companion_release_marked_latest_does_not_break_the_command(self):
        self.site.latest = 'companion-v0.42.0'
        out = self.sh('install.sh')[1]
        self.assertIn('is not an OpenBridge core release: installing v0.7.0', out)

    def test_a_chosen_version_without_its_files_is_an_error_not_another_version(self):
        code, out = self.sh('install.sh', OB_VERSION='v9.9.9')
        self.assertNotEqual(code, 0)
        self.assertIn('download or SHA-256 checksum missing for v9.9.9', out)
        self.assertFalse(self.app.exists())

    def test_the_archive_is_reproducible_and_checked(self):
        builder = _load('scripts/release/build_source.py')
        with tempfile.TemporaryDirectory() as tmp:
            again = builder.build(__version__, tmp)
            self.assertEqual(again[1], self.sha)
            self.assertEqual((Path(tmp) / (builder.ASSET + '.sha256')).read_text(encoding='utf-8').split()[0],
                             hashlib.sha256(self.archive.read_bytes()).hexdigest())


class WindowsScriptLineEndingsTest(unittest.TestCase):
    def test_windows_scripts_are_checked_out_with_crlf(self):
        rules = (ROOT / '.gitattributes').read_text(encoding='utf-8').splitlines()
        for pattern in ('*.cmd', '*.bat', '*.ps1'):
            self.assertIn(f'{pattern} text eol=crlf', rules)

if __name__ == '__main__':
    unittest.main()
