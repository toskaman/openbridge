"""`openbridge partner new` generates an integration whose own tests pass on day one."""
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

from src import partner_kit as kit


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class PartnerKitTests(unittest.TestCase):
    def test_generated_integration_passes_its_own_tests(self):
        with tempfile.TemporaryDirectory() as d:
            out = kit.generate('Acme Lamp', title='Acme Lamp', category='lamp', root=d)
            self.assertEqual(out['device'], 'acme_lamp')
            self.assertEqual(len(out['files']), 5)
            root = Path(d)
            names = []
            try:
                for name, rel in (('src.adapters.acme_lamp', 'src/adapters/acme_lamp.py'),
                                  ('src.adapters.acme_lamp_emulator', 'src/adapters/acme_lamp_emulator.py'),
                                  ('src.fabric.acme_lamp_ingest', 'src/fabric/acme_lamp_ingest.py')):
                    _load(name, root / rel)
                    names.append(name)
                tests = _load('generated_acme_lamp_tests', root / 'tests/partners/test_acme_lamp.py')
                names.append('generated_acme_lamp_tests')
                suite = unittest.defaultTestLoader.loadTestsFromModule(tests)
                result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
            finally:
                for name in names:
                    sys.modules.pop(name, None)
            self.assertEqual(result.testsRun, 6)
            self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
            self.assertIn('emulator only', (root / 'docs/partners/acme_lamp/README.md').read_text(encoding='utf-8'))

    def test_never_overwrites_and_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            dry = kit.generate('acme_plug', root=d, dry_run=True)
            self.assertFalse(dry['written'])
            self.assertFalse(any(Path(d).rglob('*.py')))
            kit.generate('acme_plug', root=d)
            with self.assertRaises(kit.KitError):
                kit.generate('acme_plug', root=d)

    def test_generated_files_carry_the_apache_licence(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = kit.generate('Acme Lamp', root=d)
            for rel in out['files']:
                text = (Path(d) / rel).read_text(encoding='utf-8')
                if rel.endswith('.py'):
                    self.assertTrue(text.startswith('# SPDX-License-Identifier: Apache-2.0'), rel)
                    self.assertIn('GNU AGPL-3.0', text)        # the imported core is not Apache
                else:
                    self.assertIn('Apache License 2.0', text)
        self.assertTrue((Path(kit.ROOT) / 'LICENSES' / 'Apache-2.0.txt').exists())
        self.assertTrue(Path(kit.__file__).read_text(encoding='utf-8').startswith('# SPDX-License-Identifier: Apache-2.0'))

    def test_names_are_checked(self):
        for bad in ('', '1lamp', 'tuya_local', 'home assistant', 'x'):
            with self.subTest(bad=bad), self.assertRaises(kit.KitError):
                kit.slugify(bad)
        self.assertEqual(kit.slugify('ENGO Glasses 3'), 'engo_glasses_3')

    def test_set_reversible_blocks_second_write_until_undo_done(self):
        # Committed contract (template since 89cb6a589c, docs/TRANSACTION_AND_UNDO.md:
        # "planning blocked while a change is pending"): one pending Undo per setting.
        # A second write is refused before anything is sent; the single Undo then
        # restores the exact initial value, read back from the device.
        with tempfile.TemporaryDirectory() as d:
            kit.generate('Acme Lamp', title='Acme Lamp', category='lamp', root=d)
            root = Path(d)
            names = []
            try:
                adapter_mod = _load('src.adapters.acme_lamp', root / 'src/adapters/acme_lamp.py')
                emu_mod = _load('src.adapters.acme_lamp_emulator', root / 'src/adapters/acme_lamp_emulator.py')
                names.extend(('src.adapters.acme_lamp', 'src.adapters.acme_lamp_emulator'))
                emu = emu_mod.AcmeLampEmulator()
                dev = adapter_mod.AcmeLamp(emu)

                r1 = dev.set_reversible('level', 70)
                self.assertEqual((r1['before'], r1['after'], r1['verified']), (50, 70, True))
                self.assertEqual(emu.state['level'], 70)
                history_after_first_write = list(emu.history)

                with self.assertRaises(adapter_mod.AcmeLampBlocked):
                    dev.set_reversible('level', 90)
                self.assertEqual(emu.state['level'], 70)
                self.assertEqual(emu.history, history_after_first_write)

                u1 = dev.undo('level')
                self.assertEqual((u1['restored'], u1['exact']), (50, True))
                self.assertEqual(emu.state['level'], 50)
                facts = {f['name']: f['value'] for f in dev.facts()}
                self.assertEqual(facts['level'], 50)

                with self.assertRaises(adapter_mod.AcmeLampBlocked):
                    dev.undo('level')
                self.assertEqual(emu.state['level'], 50)
            finally:
                for name in names:
                    sys.modules.pop(name, None)


class _DummyPartnerAdapter:
    """In-memory reference adapter implementing Contract v1 for SDK unit tests."""

    def __init__(self, fail_readback=False):
        self.state = {'power': 'off', 'level': 50}
        self._stack = []
        self._idem = {}
        self.fail_readback = fail_readback

    def describe_capabilities(self):
        return {
            'contract_version': '1.0',
            'adapter_id': 'dummy_lamp',
            'read': {'power': '', 'level': '%'},
            'writable': {'power': ('on', 'off'), 'level': {'min': 0, 'max': 100}},
            'commands': {'identify': None},
            'policy': {'firmware': 'never allowed'},
        }

    def get_state(self):
        return dict(self.state)

    def execute_action(self, action, params=None, idempotency_key=None):
        from src.sdk import AdapterBlockedError
        if idempotency_key and idempotency_key in self._idem:
            return dict(self._idem[idempotency_key])
        if action == 'firmware':
            raise AdapterBlockedError('firmware refused by policy')
        if action == 'identify':
            res = {'action': 'identify', 'verified': None, 'reversible': False}
            if idempotency_key:
                self._idem[idempotency_key] = dict(res)
            return res
        caps = self.describe_capabilities()['writable']
        if action not in caps:
            raise AdapterBlockedError('unknown action: %s' % action)
        value = (params or {}).get('value')
        spec = caps[action]
        allowed = (isinstance(value, int) and not isinstance(value, bool) and spec['min'] <= value <= spec['max']) if isinstance(spec, dict) else (value in spec)
        if not allowed:
            raise AdapterBlockedError('disallowed value %r for %s' % (value, action))
        before = self.state[action]
        if not self.fail_readback:
            self.state[action] = value
        after = self.state[action]
        verified = after == value
        undo_id = None
        if verified:
            undo_id = 'u-%d' % (len(self._stack) + 1)
            self._stack.append((undo_id, action, before))
        res = {'action': action, 'before': before, 'after': after, 'verified': verified, 'reversible': True, 'undo_id': undo_id}
        if idempotency_key:
            self._idem[idempotency_key] = dict(res)
        return res

    def undo_action(self, undo_id=None, setting=None):
        from src.sdk import AdapterUndoError
        for idx in range(len(self._stack) - 1, -1, -1):
            uid, name, prev = self._stack[idx]
            if (undo_id is None or uid == undo_id) and (setting is None or name == setting):
                self._stack.pop(idx)
                self.state[name] = prev
                return {'setting': name, 'restored': self.state[name], 'exact': self.state[name] == prev, 'undo_id': uid}
        raise AdapterUndoError('nothing to undo')

    def health_check(self):
        return {'status': 'ok', 'contract_version': '1.0'}


class PartnerSdkContractTests(unittest.TestCase):
    def test_sdk_is_apache_and_has_zero_agpl_core_imports(self):
        import ast
        sdk_dir = Path(kit.ROOT) / 'src' / 'sdk'
        for filename in ('__init__.py', 'adapter_contract.py'):
            path = sdk_dir / filename
            source = path.read_text(encoding='utf-8')
            self.assertTrue(source.startswith('# SPDX-License-Identifier: Apache-2.0'), filename)
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(alias.name.startswith('src.fabric'), alias.name)
                        self.assertFalse(alias.name.startswith('src.runtime'), alias.name)
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ''
                    self.assertFalse(mod.startswith('src.fabric'), mod)
                    self.assertFalse(mod.startswith('src.runtime'), mod)

    def test_jsonrpc_stdio_roundtrip_and_errors(self):
        from src.sdk import (
            AdapterBlockedError,
            AdapterUndoError,
            OutOfProcessAdapterHost,
            serve_adapter_stdio,
        )

        adapter = _DummyPartnerAdapter()

        def mock_stdio_transport(req_line):
            out = io.StringIO()
            handled = serve_adapter_stdio(adapter, stdin=io.StringIO(req_line), stdout=out)
            self.assertEqual(handled, 1)
            return out.getvalue()

        host = OutOfProcessAdapterHost(transport=mock_stdio_transport)
        self.assertEqual(host.health_check()['status'], 'ok')
        self.assertEqual(host.describe_capabilities()['contract_version'], '1.0')
        self.assertEqual(host.get_state(), {'power': 'off', 'level': 50})

        r1 = host.execute_action('level', {'value': 75}, idempotency_key='k1')
        self.assertTrue(r1['verified'])
        self.assertEqual(host.get_state()['level'], 75)

        r2 = host.execute_action('level', {'value': 95})
        self.assertEqual(r2['before'], 75)
        self.assertEqual(host.undo_action(setting='level')['restored'], 75)
        self.assertEqual(host.undo_action(setting='level')['restored'], 50)

        with self.assertRaises(AdapterUndoError):
            host.undo_action(setting='level')
        with self.assertRaises(AdapterBlockedError):
            host.execute_action('firmware', {'value': '2.0'})

    def test_certify_adapter_passes_over_host_and_catches_faults(self):
        from src.sdk import OutOfProcessAdapterHost, certify_adapter, serve_adapter_stdio

        adapter = _DummyPartnerAdapter()

        def mock_stdio_transport(req_line):
            out = io.StringIO()
            serve_adapter_stdio(adapter, stdin=io.StringIO(req_line), stdout=out)
            return out.getvalue()

        host = OutOfProcessAdapterHost(transport=mock_stdio_transport)
        report = certify_adapter(host)
        self.assertTrue(report['passed'], report['failures'])
        self.assertEqual(host.get_state(), {'power': 'off', 'level': 50})

        broken = _DummyPartnerAdapter(fail_readback=True)
        bad_report = certify_adapter(broken)
        self.assertFalse(bad_report['passed'])
        self.assertFalse(bad_report['checks']['read_back']['passed'])


if __name__ == '__main__':
    unittest.main()
