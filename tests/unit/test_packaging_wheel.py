"""Regression checks for non-editable wheel packaging (`openbridge`) and bundled data fallback."""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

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
                    req.split(';')[0],          # an environment marker may compare
                    f'Optional dependency {extra!r} must not use exact == pin: {req!r}',
                )

    def test_every_module_folder_and_data_file_is_packaged(self):
        """The wheel of 0.7 development lacked sdk/, spatial/ and a schema: 21 GET routes failed once installed."""
        cfg = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
        packages, src = set(cfg['packages']), ROOT / 'src'
        found = {'.'.join(('openbridge', *p.parent.relative_to(src).parts)) for p in src.rglob('*.py')}
        self.assertEqual(found - packages, set(), 'folders with Python code missing from [tool.setuptools] packages')
        shipped = set()
        for package, patterns in cfg['package-data'].items():
            for pattern in patterns:
                shipped.update(src.joinpath(*package.split('.')[1:]).glob(pattern))
        data = {p for p in src.rglob('*') if p.is_file() and p.suffix not in ('.py', '.pyc')
                and '__pycache__' not in p.parts and not any(part.endswith('.egg-info') for part in p.parts)}
        self.assertEqual(sorted(str(p.relative_to(src)) for p in data - shipped), [],
                         'data files not matched by any [tool.setuptools.package-data] pattern')

    def test_the_package_never_imports_itself_as_src_or_the_repository_tools(self):
        """`src` and `dev` exist in a checkout only; the same code is called `openbridge` once installed."""
        bad = []
        for path in sorted((ROOT / 'src').rglob('*.py')):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ''] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
                bad += ['%s:%d %s' % (path.relative_to(ROOT), node.lineno, n) for n in names
                        if n.split('.')[0] in ('src', 'openbridge', 'dev', 'scripts', 'tests')]
        self.assertEqual(bad, [], 'use relative imports')

    def test_files_bundled_at_build_time_exist(self):
        tree = ast.parse((ROOT / 'setup.py').read_text(encoding='utf-8'))
        patterns = next(ast.literal_eval(n.value) for n in tree.body
                        if isinstance(n, ast.Assign) and n.targets[0].id == 'BUNDLED')
        for pattern in patterns:
            self.assertTrue(list(ROOT.glob(pattern)), pattern)

    def test_only_optional_packages_are_imported_and_never_at_module_level_without_a_guard(self):
        """Standard library only: a bare top-level `import yaml` broke four routes for everyone without PyYAML."""
        stdlib = set(sys.stdlib_module_names)
        bad = []
        for path in sorted((ROOT / 'src').rglob('*.py')):
            for node in ast.parse(path.read_text(encoding='utf-8')).body:      # module level, outside try/if
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ''] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
                bad += ['%s:%d %s' % (path.relative_to(ROOT), node.lineno, n) for n in names
                        if n.split('.')[0] not in stdlib]
        self.assertEqual(bad, [])

    def test_tuya_link_tool_is_the_packaged_module(self):
        from dev import tuya_link
        from src.adapters import tuya_link as packaged
        self.assertIs(tuya_link, packaged)

    def test_a_wheel_never_reads_the_files_of_other_projects(self):
        """In site-packages, `../README.md` belongs to somebody else."""
        from src.runtime import _paths
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'README.md').write_text('another project', encoding='utf-8')
            with mock.patch.object(_paths, 'PACKAGE_DIR', Path(tmp) / 'openbridge'):
                self.assertIsNone(_paths.source_root())
                self.assertIn('_bundled', _paths.resolve_data('README.md', Path(tmp)).parts)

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
            # From a copy: setuptools leaves build/ in the source folder, and old files there end up in the next wheel.
            source = Path(tmp) / 'source'
            source.mkdir()
            for name in ('src', 'docs', 'LICENSES'):
                shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns('__pycache__', 'evidence', 'assets', 'media'))
            (source / 'docs' / 'evidence').mkdir()
            for name in ('docs/evidence/demo-replay-s5-s5b.json', 'pyproject.toml', 'setup.py', 'MANIFEST.in', 'LICENSE',
                         'README.md', 'README.fr.md'):
                shutil.copy2(ROOT / name, source / name)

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
                    str(source),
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
                "assert openbridge.runtime.whats_new.entries('en') and openbridge.runtime.whats_new.entries('fr'); "
                "import openbridge.spatial.gateway, openbridge.sdk.adapter_contract, openbridge.runtime.routing; "
                "assert 'src' not in sys.modules; "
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
