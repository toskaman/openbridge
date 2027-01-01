"""Python packages installed by CI come from the hash-locked files of .github/requirements, so an upstream release
cannot break or change a run. The only other install is the wheel the same job has just built."""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GITHUB = ROOT / '.github'


def installs():
    for path in sorted((GITHUB / 'workflows').glob('*.yml')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.lstrip().startswith('#'):
                continue
            for args in re.findall(r'\bpip install ([^\n;&|)]+)', line):
                yield path.name, args.strip()


class CiPinnedInstalls(unittest.TestCase):
    def test_every_install_is_locked_or_a_wheel_built_here(self):
        found = list(installs())
        self.assertTrue(any('--require-hashes' in args for _, args in found))   # the check still detects something
        loose = [(name, args) for name, args in found
                 if '--require-hashes' not in args and args != '--no-deps openbridge-*.whl']
        self.assertEqual(loose, [])

    def test_lock_files_exist_and_carry_hashes(self):
        named = {ref for _, args in installs() for ref in re.findall(r'requirements/([\w-]+)\.txt', args)}
        locks = {p.stem: p.read_text(encoding='utf-8') for p in (GITHUB / 'requirements').glob('*.txt')}
        self.assertEqual(named, set(locks))
        for name, text in locks.items():
            with self.subTest(name):
                self.assertTrue((GITHUB / 'requirements' / (name + '.in')).is_file())
                packages = [p for p in re.split(r'(?m)^(?=[A-Za-z0-9])', text) if not p.startswith('#')]
                self.assertTrue(packages)
                self.assertEqual([p.split()[0] for p in packages if '--hash=sha256:' not in p], [])

    def test_ci_uses_the_developer_versions(self):
        group = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['dependency-groups']['dev']
        locked = (GITHUB / 'requirements/dev.in').read_text(encoding='utf-8').split()
        self.assertEqual(sorted(locked), sorted(group))

    def test_imagemath_is_never_used(self):
        # CVE-2026-137940: Pillow's ImageMath can crash on a crafted image. Nothing here may call it.
        hits = [str(p.relative_to(ROOT)) for folder in ('src', 'dev', 'scripts') for p in (ROOT / folder).rglob('*.py')
                if re.search(r'\bImageMath\b', p.read_text(encoding='utf-8', errors='replace'))]
        self.assertEqual(hits, [])


if __name__ == '__main__':
    unittest.main()
