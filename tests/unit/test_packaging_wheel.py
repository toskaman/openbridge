"""Regression checks for non-editable wheel packaging (`openbridge`) and bundled data fallback."""
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from src.runtime._paths import resolve_data, top_package

ROOT = Path(__file__).resolve().parents[2]


class TestPackagingWheel(unittest.TestCase):
    def test_bundled_data_matches_repo_byte_for_byte(self):
        bundled_root = ROOT / 'src' / '_bundled'
        for rel_dir in (Path('config'), Path('docs') / 'schemas'):
            src_dir = ROOT / rel_dir
            dst_dir = bundled_root / rel_dir
            self.assertTrue(dst_dir.is_dir(), f'Missing bundled directory: {dst_dir}')

            bundled_files = sorted(p for p in dst_dir.rglob('*') if p.is_file())
            self.assertTrue(bundled_files, f'No bundled files found under {dst_dir}')
            for bundled in bundled_files:
                rel = bundled.relative_to(dst_dir)
                original = src_dir / rel
                self.assertTrue(original.is_file(), f'Bundled file has no repo counterpart: {rel}')
                self.assertEqual(
                    bundled.read_bytes(),
                    original.read_bytes(),
                    f'Bundled copy drifted from repo source: {rel_dir / rel}',
                )

            repo_files = sorted(
                p for p in src_dir.rglob('*')
                if p.is_file() and (p.parent == src_dir or p.parent.name == 'voice_profiles')
            )
            for original in repo_files:
                rel = original.relative_to(src_dir)
                bundled = dst_dir / rel
                self.assertTrue(bundled.is_file(), f'Repo file missing from _bundled: {rel_dir / rel}')
                self.assertEqual(
                    bundled.read_bytes(),
                    original.read_bytes(),
                    f'Repo source drifted from bundled copy: {rel_dir / rel}',
                )

    def test_pyproject_wheel_metadata_and_relaxed_optional_deps(self):
        data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        project = data['project']
        setuptools_cfg = data['tool']['setuptools']

        self.assertEqual(setuptools_cfg.get('package-dir'), {'openbridge': 'src'})
        packages = setuptools_cfg.get('packages')
        self.assertIsInstance(packages, list)
        self.assertIn('openbridge', packages)
        for pkg in packages:
            self.assertFalse(
                pkg == 'src' or pkg.startswith('src.'),
                f'pyproject.toml must not package src*: {pkg!r}',
            )

        pkg_data = setuptools_cfg.get('package-data', {})
        for key in pkg_data:
            self.assertFalse(
                key == 'src' or key.startswith('src.'),
                f'package-data must use openbridge.* keys, found {key!r}',
            )
        self.assertIn('openbridge', pkg_data)
        for pattern in ('_bundled/config/*', '_bundled/config/voice_profiles/*', '_bundled/docs/schemas/*'):
            self.assertIn(pattern, pkg_data['openbridge'])

        scripts = project.get('scripts', {})
        self.assertEqual(scripts.get('openbridge'), 'openbridge.cli:main')
        self.assertEqual(scripts.get('openbridge-server'), 'openbridge.server:main')
        self.assertEqual(
            setuptools_cfg.get('dynamic', {}).get('version'),
            {'attr': 'openbridge.__version__'},
        )

        opt_deps = project.get('optional-dependencies', {})
        self.assertTrue(opt_deps)
        for extra, reqs in opt_deps.items():
            for req in reqs:
                self.assertNotIn(
                    '==',
                    req,
                    f'Optional dependency {extra!r} must not use exact == pin: {req!r}',
                )

    def test_resolve_data_prefers_repo_and_falls_back_to_bundled(self):
        self.assertEqual(top_package(), 'src')

        repo_hit = resolve_data('config/runtime_models.json', repo_root=ROOT)
        self.assertEqual(repo_hit, ROOT / 'config' / 'runtime_models.json')
        self.assertNotIn('_bundled', repo_hit.parts)

        with tempfile.TemporaryDirectory() as tmp:
            missing_root = Path(tmp) / 'no_repo_here'
            fallback = resolve_data('config/runtime_models.json', repo_root=missing_root)
            self.assertTrue(fallback.is_file(), f'Bundled fallback missing: {fallback}')
            self.assertIn('_bundled', fallback.parts)
            self.assertEqual(
                fallback.read_bytes(),
                (ROOT / 'config' / 'runtime_models.json').read_bytes(),
            )

            no_root = resolve_data('docs/schemas/openbridge-ui.schema.json')
            self.assertTrue(no_root.is_file(), f'Bundled schema missing: {no_root}')
            self.assertIn('_bundled', no_root.parts)

    def test_wheel_install_excludes_src_and_imports_outside_repo(self):
        try:
            import pip  # noqa: F401
            import setuptools
        except ImportError:
            self.skipTest('setuptools and pip are required for wheel install test')

        major = int(str(getattr(setuptools, '__version__', '0')).split('.')[0])
        if major < 77:
            self.skipTest(f'setuptools>=77 required for PEP 639 metadata (found {setuptools.__version__})')

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'site'
            work = Path(tmp) / 'outside'
            work.mkdir()

            install = subprocess.run(
                [
                    sys.executable,
                    '-m',
                    'pip',
                    'install',
                    '--no-build-isolation',
                    '--no-deps',
                    '--target',
                    str(target),
                    str(ROOT),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(
                install.returncode,
                0,
                f'Wheel target install failed:\nSTDOUT:\n{install.stdout}\nSTDERR:\n{install.stderr}',
            )
            self.assertFalse((target / 'src').exists(), 'src/ must not be installed into site-packages')
            self.assertTrue((target / 'openbridge').is_dir(), 'openbridge/ package missing from target')
            self.assertTrue(
                (target / 'openbridge' / '_bundled' / 'config' / 'runtime_models.json').is_file(),
                'Bundled runtime_models.json missing from installed wheel',
            )

            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
            env['PYTHONPATH'] = str(target)
            code = (
                "import sys, openbridge, openbridge.cli, openbridge.runtime.edition, "
                "openbridge.ai.registry, openbridge.ai.partner_voice, "
                "openbridge.runtime.device_profiles, openbridge.runtime.custom_ui, "
                "openbridge.runtime.whats_new, openbridge.runtime.demo_replay; "
                "assert 'src' not in sys.modules; "
                "assert openbridge.ai.registry.load(); "
                "assert openbridge.runtime.edition.current() in ('full', 'demo'); "
                "assert openbridge.runtime.custom_ui.SCHEMA_PATH.is_file(); "
                "assert openbridge.runtime.device_profiles.SCHEMA_PATH.is_file(); "
                "assert isinstance(openbridge.runtime.whats_new.entries(), list); "
                "print('WHEEL_IMPORT_OK', openbridge.__version__)"
            )
            check = subprocess.run(
                [sys.executable, '-c', code],
                cwd=str(work),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(
                check.returncode,
                0,
                f'Installed wheel import check failed:\nSTDOUT:\n{check.stdout}\nSTDERR:\n{check.stderr}',
            )
            self.assertIn('WHEEL_IMPORT_OK', check.stdout)


if __name__ == '__main__':
    unittest.main()
