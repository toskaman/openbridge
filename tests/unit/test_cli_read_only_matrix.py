"""Execute the read-only CLI matrix with seeds, hermetic guards and snapshots.

This is the fourth test suite: it classifies a representative set of read-only
commands, then executes each one against a temporary private/evidence tree.
The tree is seeded explicitly, every network/subprocess/Core path is mocked,
the JSON document is normalized and compared with ``tests/cli/snapshots.json``,
and every file and directory the CLI can write is checked byte-for-byte
before/after. The matrix is read-only on an initialized profile; commands that
also create their storage on first use are marked ``initializes`` in the
manifest. Regenerate snapshots deliberately with
``UPDATE_READ_ONLY_SNAPSHOTS=1``; the normal run never writes the snapshot file.
"""
import argparse
import contextlib
import io
import itertools
import json
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import cli
from tests.cli import read_only_matrix as matrix


def _environment(root):
    root = Path(root)
    return {
        'LOCALAPPDATA': str(root / 'local'),
        'OPENBRIDGE_EVIDENCE_DIR': str(root / 'evidence'),
        'OPENBRIDGE_AI_PROVIDERS': str(
            root / 'local' / 'OpenBridge' / 'ai_providers.json'),
        'OB_EDITION': 'full',
    }


def _walk(parser, path=()):
    sub = next((a for a in parser._actions
                if isinstance(a, argparse._SubParsersAction)), None)
    if sub is None:
        yield path, parser
        return
    for name, child in sub.choices.items():
        yield from _walk(child, path + (name,))


def _snapshot_tree(root):
    out = {}
    for path in sorted(Path(root).rglob('*')):
        relative = str(path.relative_to(root)).replace('\\', '/')
        if path.is_dir():
            out[relative + '/'] = b''
        elif path.is_file():
            out[relative] = path.read_bytes()
    return out


def _normalize(value, root):
    """Replace machine-specific paths and interpreter facts in a JSON document."""
    root = Path(root)
    replacements = (
        ('<EVIDENCE>', root / 'evidence'),
        ('<PRIVATE>', root / 'local' / 'OpenBridge'),
        ('<ROOT>', root),
    )
    if isinstance(value, str):
        for label, path in replacements:
            for variant in (str(path), str(path).replace('\\', '/')):
                value = value.replace(variant, label)
        # Keep snapshots identical on Windows, Linux and macOS.
        for label in ('<EVIDENCE>', '<PRIVATE>', '<ROOT>'):
            value = value.replace(label + '\\', label + '/')
        return value
    if isinstance(value, list):
        return [_normalize(item, root) for item in value]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key == 'python' and isinstance(item, str):
                out[key] = '<PYTHON>'
            elif key == 'platform' and isinstance(item, str):
                out[key] = '<PLATFORM>'
            elif key == 'version' and isinstance(item, str):
                # The package version changes on release, not the CLI contract.
                out[key] = '<VERSION>'
            else:
                out[key] = _normalize(item, root)
        return out
    return value


class HermeticGuards:
    """Fail closed if a supposedly read-only command reaches outside its seeds."""

    def __init__(self, mocks=matrix.COMMON_MOCKS):
        self.mocks = frozenset(mocks)

    def __enter__(self):
        self._stack = contextlib.ExitStack()
        targets = (
            ('socket.create_connection', 'network'),
            ('socket.socket.connect', 'network'),
            ('subprocess.Popen', 'subprocess'),
            ('subprocess.run', 'subprocess'),
            ('subprocess.call', 'subprocess'),
            ('subprocess.check_call', 'subprocess'),
            ('subprocess.check_output', 'subprocess'),
            ('os.system', 'subprocess'),
        )
        for target, kind in targets:
            if kind in self.mocks:
                self._stack.enter_context(mock.patch(
                    target, side_effect=AssertionError(
                        'read-only command attempted %s' % kind)))
        if 'core' in self.mocks:
            self._stack.enter_context(mock.patch.object(
                cli, 'Core', side_effect=AssertionError(
                    'read-only command constructed the in-process Core')))
        if 'network' in self.mocks:
            self._stack.enter_context(mock.patch.object(
                cli, 'http_call', side_effect=AssertionError(
                    'read-only command attempted an HTTP server call')))
            self._stack.enter_context(mock.patch.object(
                cli, 'build_opener', side_effect=AssertionError(
                    'read-only command attempted an HTTP client call')))
        if 'vault' in self.mocks:
            self._stack.enter_context(mock.patch(
                'src.ai.custom_provider.api_key', return_value=None))
        return self

    def __exit__(self, *exc):
        return self._stack.__exit__(*exc)


class ReadOnlyMatrixTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = mock.patch.dict(os.environ, _environment(self.root))
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_classification_covers_the_real_parser_once(self):
        self.assertGreaterEqual(len(matrix.CASES), 12)
        self.assertLessEqual(len(matrix.CASES), 20)
        self.assertEqual(len({case.key for case in matrix.CASES}), len(matrix.CASES))

        classified = tuple(itertools.chain.from_iterable(matrix.CLASSES.values()))
        self.assertEqual(set(classified), {case.command for case in matrix.CASES})
        self.assertEqual(len(classified), len({case.command for case in matrix.CASES}))
        self.assertEqual(set(matrix.CLASSES), {case.category for case in matrix.CASES})
        self.assertEqual(set(matrix.EXCLUDED) & {case.command for case in matrix.CASES}, set())
        self.assertEqual(sum(1 for case in matrix.CASES if case.read_only), 15)
        self.assertEqual(sum(1 for case in matrix.CASES if case.initializes), 5)

        leaves = dict(_walk(cli.build_parser()))
        for command, reason in matrix.EXCLUDED.items():
            self.assertIn(command, leaves)
            self.assertTrue(reason)
        for case in matrix.CASES:
            with self.subTest(command=case.key):
                self.assertIn(case.path, leaves)
                parser = leaves[case.path]
                self.assertEqual(parser._defaults['command_name'], ' '.join(case.path))
                self.assertTrue(callable(parser._defaults['func']))
                self.assertNotIn(case.key, cli.PRIVILEGED)
                self.assertIn(case.seed, matrix.SEEDS)
                self.assertEqual(case.mocks, matrix.COMMON_MOCKS)
                self.assertTrue(case.category)

        self.assertEqual(
            {case.path for case in matrix.CASES if case.initializes},
            {('sessions', 'list'), ('sessions', 'inspect'),
             ('workflows', 'list'), ('workflows', 'summary'),
             ('capabilities', 'list')})

    def test_seeds_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, seed in matrix.SEEDS.items():
                with self.subTest(seed=name):
                    seed(root)
                    first = _snapshot_tree(root)
                    seed(root)
                    self.assertEqual(_snapshot_tree(root), first)

    def test_unseeded_read_only_commands_leave_a_fresh_tree_empty(self):
        for case in matrix.CASES:
            if case.seed != 'none' or case.initializes:
                continue
            with self.subTest(command=case.key), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with mock.patch.dict(os.environ, _environment(root)), \
                        HermeticGuards(case.mocks):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), \
                            contextlib.redirect_stderr(err):
                        code = cli.main(['--json', *case.command])
                self.assertEqual(code, 0, out.getvalue() + err.getvalue())
                self.assertEqual(err.getvalue(), '')
                self.assertEqual(_snapshot_tree(root), {})

    def test_first_use_initializers_execute_on_a_fresh_profile(self):
        expected = {
            ('sessions', 'list'): (0, {
                'local/OpenBridge/cli_sessions.json',
                'local/OpenBridge/cli_sessions.lock'}),
            ('sessions', 'inspect'): (2, {
                'local/OpenBridge/cli_sessions.json',
                'local/OpenBridge/cli_sessions.lock'}),
            ('workflows', 'list'): (0, {'local/OpenBridge/cli_workflows.lock'}),
            ('workflows', 'summary'): (2, {'local/OpenBridge/cli_workflows.lock'}),
            ('capabilities', 'list'): (0, {'local/OpenBridge/capabilities/'}),
        }
        self.assertEqual(set(expected), set(matrix.FIRST_USE_INITIALIZERS))
        by_path = {case.path: case for case in matrix.CASES}
        for path, (expected_code, expected_paths) in expected.items():
            case = by_path[path]
            with self.subTest(command=case.key), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with mock.patch.dict(os.environ, _environment(root)), \
                        HermeticGuards(case.mocks):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), \
                            contextlib.redirect_stderr(err):
                        code = cli.main(['--json', *case.command])
                self.assertEqual(code, expected_code,
                                 out.getvalue() + err.getvalue())
                tree = _snapshot_tree(root)
                self.assertEqual(
                    set(tree) - {'local/', 'local/OpenBridge/'}, expected_paths)

    def test_each_command_matches_its_snapshot_and_leaves_state_untouched(self):
        update = os.environ.get('UPDATE_READ_ONLY_SNAPSHOTS') == '1'
        observed = {}
        for case in matrix.CASES:
            with self.subTest(command=case.key), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                matrix.SEEDS[case.seed](root)
                before = _snapshot_tree(root)
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.dict(os.environ, _environment(root)), \
                        HermeticGuards(case.mocks):
                    with contextlib.redirect_stdout(out), \
                            contextlib.redirect_stderr(err):
                        code = cli.main(['--json', *case.command])
                self.assertEqual(code, 0, out.getvalue() + err.getvalue())
                self.assertEqual(err.getvalue(), '')
                self.assertNotIn('Traceback', out.getvalue())
                doc = json.loads(out.getvalue())
                self.assertEqual(doc['cli_version'], 1)
                self.assertEqual(doc['command'], ' '.join(case.path))
                self.assertTrue(doc['ok'], doc)
                self.assertIsNone(doc['error'])
                self.assertEqual(_snapshot_tree(root), before,
                                 'read-only command wrote owner state: %s' % case.key)
                normalized = _normalize(doc, root)
                self.assertNotIn(str(root), json.dumps(normalized))
                observed[case.key] = normalized

        snapshot_before = matrix.SNAPSHOT_FILE.read_bytes()
        if update:
            matrix.SNAPSHOT_FILE.write_text(
                json.dumps(observed, indent=2, sort_keys=True) + '\n',
                encoding='utf-8')
        else:
            self.assertEqual(matrix.SNAPSHOT_FILE.read_bytes(), snapshot_before,
                             'the normal run must not rewrite snapshots')
        expected = json.loads(matrix.SNAPSHOT_FILE.read_text(encoding='utf-8'))
        for key in sorted(set(observed) | set(expected)):
            self.assertIn(key, observed, 'missing observed snapshot: %s' % key)
            self.assertIn(key, expected, 'unexpected observed snapshot: %s' % key)
            self.assertEqual(observed[key], expected[key],
                             'snapshot mismatch: %s' % key)


if __name__ == '__main__':
    unittest.main()
