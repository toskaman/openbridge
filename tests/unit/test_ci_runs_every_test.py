"""CI runs `python -m unittest discover -s tests`. That command silently ignores two kinds of test files: those in a
folder without `__init__.py`, and pytest-style functions outside a TestCase. Each such file must be named in the
pytest step of verify.yml, or nobody notices that it never runs."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / 'tests'


def ignored_by_unittest(path):
    """True when unittest discovery would not run every test of this file."""
    folder = path.parent
    while folder != TESTS:
        if not (folder / '__init__.py').is_file():
            return True
        folder = folder.parent
    source = path.read_text(encoding='utf-8')
    functions = [n for n in ast.parse(source).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_')]
    return bool(functions) and 'FunctionTestCase' not in source


class CiRunsEveryTest(unittest.TestCase):
    def test_files_unittest_ignores_are_in_the_pytest_step(self):
        workflow = (ROOT / '.github' / 'workflows' / 'verify.yml').read_text(encoding='utf-8')
        steps = ' '.join(line for line in workflow.splitlines() if 'python -m pytest' in line).split()
        ignored = [p.relative_to(ROOT).as_posix() for p in sorted(TESTS.rglob('test_*.py')) if ignored_by_unittest(p)]
        self.assertIn('tests/spatial/test_spatial_gateway.py', ignored)      # the check itself still detects something
        self.assertEqual([p for p in ignored if p not in steps], [], 'add these files to the pytest step of verify.yml')


if __name__ == '__main__':
    unittest.main()
