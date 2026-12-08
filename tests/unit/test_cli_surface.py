"""Inventory coverage for every OpenBridge CLI command path.

The behavioural tests live in ``test_cli.py`` and ``test_cli_read_only.py``.
This module complements them by
walking the real argparse tree, so a newly added command cannot ship without a
handler, a help page, a unique command name, or normal argument-error handling.
No command handler is executed.
"""
import argparse
import contextlib
import io
import unittest

from src import cli


def _walk(parser, path=()):
    """Yield (path, parser) for every leaf parser and (path, None) for groups."""
    sub = next((a for a in parser._actions
                if isinstance(a, argparse._SubParsersAction)), None)
    if sub is None:
        yield path, parser
        return
    yield path, None
    for name, child in sub.choices.items():
        yield from _walk(child, path + (name,))


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def _minimal_required(parser):
    """Fill required positionals/options so an unknown-option probe reaches argparse."""
    argv = []
    for action in parser._actions:
        if not action.required:
            continue
        if action.choices:
            value = str(next(iter(action.choices)))
        elif action.type is int:
            value = '1'
        elif action.type is float:
            value = '1.0'
        else:
            value = 'x'
        count = action.nargs if isinstance(action.nargs, int) else 1
        if action.option_strings:
            argv.append(action.option_strings[0])
        argv.extend([value] * max(1, count))
    return argv


class CliSurface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = cli.build_parser()
        cls.rows = list(_walk(cls.parser))
        cls.leaves = [(path, parser) for path, parser in cls.rows if parser is not None]
        cls.groups = [path for path, parser in cls.rows if parser is None and path]

    def test_the_whole_cli_surface_is_discovered(self):
        self.assertGreaterEqual(len(self.leaves), 120)
        self.assertIn(('dashboards', 'install'), [p for p, _ in self.leaves])
        self.assertIn(('test', 'hardware'), [p for p, _ in self.leaves])
        self.assertIn(('agent', 'start'), [p for p, _ in self.leaves])

    def test_every_leaf_has_a_handler_and_a_unique_command_name(self):
        names = []
        for path, parser in self.leaves:
            with self.subTest(command=' '.join(path)):
                self.assertIn('func', parser._defaults)
                self.assertTrue(callable(parser._defaults['func']))
                name = parser._defaults.get('command_name')
                self.assertEqual(name, ' '.join(path))
                names.append(name)
        self.assertEqual(len(names), len(set(names)))

    def test_every_leaf_and_group_has_a_help_page(self):
        for path, _ in self.rows:
            with self.subTest(command=' '.join(path) or '<root>'):
                code, out, err = _run(list(path) + ['--help'])
                self.assertEqual(code, 0)
                self.assertIn('usage:', out)
                self.assertNotIn('Traceback', out + err)

    def test_every_leaf_rejects_an_unknown_option(self):
        for path, parser in self.leaves:
            with self.subTest(command=' '.join(path)):
                argv = list(path) + _minimal_required(parser) + ['--definitely-not-an-option']
                code, out, err = _run(argv)
                self.assertEqual(code, 2)
                self.assertIn('unrecognized arguments', err)
                self.assertNotIn('Traceback', out + err)

    def test_groups_without_a_subcommand_are_argument_errors(self):
        for path in self.groups:
            with self.subTest(command=' '.join(path)):
                code, out, err = _run(list(path))
                self.assertEqual(code, 2)
                self.assertIn('usage:', err)
                self.assertNotIn('Traceback', out + err)

    def test_help_lists_every_top_level_command(self):
        code, out, err = _run(['--help'])
        self.assertEqual((code, err), (0, ''))
        top = self.parser._subparsers._group_actions[0].choices
        self.assertGreaterEqual(len(top), 30)
        for name in top:
            with self.subTest(command=name):
                self.assertIn(name, out)
