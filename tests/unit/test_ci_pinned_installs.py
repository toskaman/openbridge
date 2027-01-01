"""Python packages installed by CI come from the hash-locked files of .github/requirements, so an upstream release
cannot break or change a run. The exceptions below are deliberate; each one says why."""
import re
import unittest
from pathlib import Path

GITHUB = Path(__file__).resolve().parents[2] / '.github'
ALLOWED = {
    '--group dev': 'every version is exact in pyproject.toml, which Dependabot updates',
    '".[all]"': 'the weekly audit must look at the newest versions a user would get',
}


def installs():
    for path in sorted((GITHUB / 'workflows').glob('*.yml')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.lstrip().startswith('#'):
                continue
            for args in re.findall(r'\bpip install ([^\n;&|)]+)', line):
                yield path.name, args.strip()


class CiPinnedInstalls(unittest.TestCase):
    def test_every_install_is_locked_or_a_known_exception(self):
        found = list(installs())
        self.assertTrue(any('--require-hashes' in args for _, args in found))   # the check still detects something
        loose = [(name, args) for name, args in found
                 if args not in ALLOWED and '--require-hashes' not in args
                 and not (args.startswith('--no-deps ') and args.endswith('.whl'))]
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


if __name__ == '__main__':
    unittest.main()
