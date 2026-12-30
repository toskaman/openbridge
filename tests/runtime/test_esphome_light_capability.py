"""ESPHome light in the capability graph: published operations match what the primitives really do.

Everything here runs against the ESPHome emulator. It proves the software path, never a physical light.
"""
import functools
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from src.adapters import esphome_light
from src.adapters.esphome_light_emulator import EsphomeLightEmulator
from src.fabric import discovery
from src.fabric.contracts import Capability, Identifier, Link
from src.fabric.esphome_light_ingest import ingest_esphome_light
from src.fabric.registry import Registry
from src.runtime.capabilities import check_invariants, describe
from src.runtime.primitives import PRIMITIVES, Executor, PrimitiveError, validate
from src.spatial.demo_director import SpatialRbacPolicy


def _context(registry, adapters):
    ctx = SimpleNamespace(fabric_registry=registry, fabric_salt=b'salt', android=None, relays=None, agent=None,
                          fabric_lock=threading.Lock(), fabric_adapters=lambda providers=None: adapters,
                          fabric_snapshot=registry.snapshot())
    ctx.runtime_executor = Executor(ctx)
    return ctx


def _adapter_light(emulated=True):
    """A light with a configured adapter, kept for the whole session (via ESPHOME_LIGHT)."""
    light = esphome_light.EsphomeLight(EsphomeLightEmulator())
    registry = Registry()
    ingest_esphome_light(registry, light, b'salt', 'serial-1', emulated=emulated)
    ctx = _context(registry, {'esphome_light': light})
    return ctx, ctx.fabric_snapshot['devices'][0]['key']


def _mdns_light(status='REAL_HARDWARE_VERIFIED'):
    """A light known from its mDNS endpoint only, as the discovery probe records it (via ESPHOME_HTTP)."""
    registry = Registry()
    key = registry.upsert([Identifier('mdns_instance', 'light-1', True)], category='iot', label='Light', observations=[])
    registry.devices[key].setdefault('endpoints', {})['_esphomelib._tcp'] = '192.0.2.50:6053'
    registry.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'MDNS'))
    registry.capability(key, Capability('esphome_light_setting', 'write', status, 'ESPHOME_HTTP', 'http://192.0.2.50:80'))
    return _context(registry, {}), key


def _descriptor(ctx, name='esphome_light_setting'):
    found = [d for d in describe(ctx.fabric_snapshot) if d.name == name]
    assert len(found) == 1, found
    return found[0]


class PublishedOperations(unittest.TestCase):
    def test_light_with_an_adapter_exposes_set_and_exact_undo(self):
        ctx, _key = _adapter_light()
        d = _descriptor(ctx)
        self.assertEqual((d.readable, d.controllable, d.reversible, d.reversibility), (True, True, True, 'EXACT'))
        self.assertEqual(d.operations, ('esphome_light_setting', 'esphome_light_undo'))
        self.assertEqual(check_invariants(d), [])

    def test_consent_is_asked_for_and_never_shown_as_granted(self):
        ctx, _key = _adapter_light()
        self.assertEqual([(p.name, p.granted, p.obtained_by) for p in _descriptor(ctx).permissions],
                         [('owner_consent', False, 'consent')])

    def test_light_found_by_mdns_only_exposes_set_and_undo_with_its_own_limits(self):
        ctx, _key = _mdns_light()
        d = _descriptor(ctx)
        self.assertEqual((d.controllable, d.reversible, d.reversibility), (True, True, 'EXACT'))
        self.assertEqual(d.operations, ('esphome_light_setting', 'esphome_light_undo'))
        self.assertTrue(any('latest change' in x for x in d.limitations))
        self.assertTrue(any('Backlight' in x for x in d.limitations))
        self.assertEqual(check_invariants(d), [])

    def test_unavailable_light_exposes_nothing(self):
        for status in ('BLOCKED', 'NOT_SUPPORTED'):
            with self.subTest(status=status):
                d = _descriptor(_mdns_light(status)[0])
                self.assertEqual((d.readable, d.controllable, d.reversible), (False, False, False))
                self.assertEqual((d.operations, d.parameters, d.reversibility), ((), {}, 'NONE'))
                self.assertEqual(check_invariants(d), [])

    def test_emulated_light_is_never_reported_as_physical_proof(self):
        self.assertEqual(_descriptor(_adapter_light()[0]).verified, 'SIMULATED_VERIFIED')
        self.assertEqual(_descriptor(_adapter_light(emulated=False)[0]).verified, 'IMPLEMENTED_UNVERIFIED')

    def test_momentary_commands_stay_unexposed_because_no_primitive_runs_them(self):
        self.assertNotIn('esphome_light_command', PRIMITIVES)
        d = _descriptor(_adapter_light()[0], 'esphome_light_command')
        self.assertEqual((d.controllable, d.operations, d.parameters), (False, (), {}))

    def test_describing_one_light_does_not_change_the_next(self):
        before = _descriptor(_adapter_light()[0]).limitations
        _descriptor(_mdns_light()[0])
        self.assertEqual(_descriptor(_adapter_light()[0]).limitations, before)


class PublishedParameters(unittest.TestCase):
    def setUp(self):
        self.ctx, self.key = _adapter_light()
        self.parameters = _descriptor(self.ctx).parameters
        self.schema = PRIMITIVES['esphome_light_setting'].input_schema

    def test_parameters_match_the_primitive_schema(self):
        self.assertEqual(self.parameters['setting']['enum'], self.schema['properties']['setting']['enum'])
        self.assertEqual(self.parameters['value']['type'], self.schema['properties']['value']['type'])
        self.assertEqual(self.parameters['value']['maxLength'], self.schema['properties']['value']['maxLength'])
        self.assertEqual(set(self.parameters['value']['by_setting']), set(self.parameters['setting']['enum']))

    def test_published_ranges_match_the_adapter(self):
        by_setting = self.parameters['value']['by_setting']
        self.assertEqual(tuple(by_setting['power']['enum']), esphome_light.WRITABLE['power'])
        self.assertEqual((by_setting['brightness']['minimum'], by_setting['brightness']['maximum']),
                         (min(esphome_light.WRITABLE['brightness']), max(esphome_light.WRITABLE['brightness'])))

    def test_every_published_bound_runs_and_is_undone(self):
        by_setting = self.parameters['value']['by_setting']
        bounds = [('power', v) for v in by_setting['power']['enum']]
        bounds += [('brightness', str(by_setting['brightness'][k])) for k in ('minimum', 'maximum')]
        for setting, value in bounds:
            with self.subTest(setting=setting, value=value):
                r = self.ctx.runtime_executor.execute('esphome_light_setting', self.key, {'setting': setting, 'value': value}, consent=True)
                self.assertEqual(r['state'], 'VERIFIED', r['errors'])
                u = self.ctx.runtime_executor.execute('esphome_light_undo', self.key, {'setting': setting}, consent=True)
                self.assertEqual((u['state'], u['after']), ('REVERTED', r['before']), u['errors'])

    def test_what_is_not_published_is_refused(self):
        for params in ({'setting': 'switch', 'value': 'on'}, {'setting': 'brightness', 'value': 80}):
            with self.subTest(params=params), self.assertRaises(PrimitiveError):
                validate(self.schema, params)
        r = self.ctx.runtime_executor.execute('esphome_light_setting', self.key, {'setting': 'brightness', 'value': '101'}, consent=True)
        self.assertEqual(r['state'], 'BLOCKED')
        r = self.ctx.runtime_executor.execute('esphome_light_setting', self.key, {'setting': 'power', 'value': 'on'})
        self.assertIn('CONSENT_REQUIRED', ' '.join(r['errors']))


class MdnsOnlyRoute(unittest.TestCase):
    """The stock server has no kept ESPHome adapter: one is built for every call."""

    def setUp(self):
        self.ctx, self.key = _mdns_light()
        self.emulator = EsphomeLightEmulator()     # brightness 50, power off
        patch = mock.patch.object(esphome_light, 'EsphomeLightTransport', lambda *a, **k: self.emulator)
        patch.start()
        self.addCleanup(patch.stop)

    def _set(self, setting, value, key=None):
        return self.ctx.runtime_executor.execute('esphome_light_setting', key or self.key, {'setting': setting, 'value': value}, consent=True)

    def _undo(self, setting, key=None):
        return self.ctx.runtime_executor.execute('esphome_light_undo', key or self.key, {'setting': setting}, consent=True)

    def test_undo_restores_the_value_before_the_change_once(self):
        self.assertEqual(self._set('brightness', '80')['state'], 'VERIFIED')
        u = self._undo('brightness')
        self.assertEqual((u['state'], u['after'], self.emulator.state['brightness']), ('REVERTED', 50, 50), u['errors'])
        self.assertIn('NOTHING_TO_UNDO', ' '.join(self._undo('brightness')['errors']))

    def test_changes_in_a_row_are_not_blocked_and_undo_covers_the_latest(self):
        """The CrowPanel sends Off, 50% and 100% one after the other."""
        for value in ('80', '20', '100'):
            self.assertEqual(self._set('brightness', value)['state'], 'VERIFIED')
        self.assertEqual(self._undo('brightness')['after'], 20)

    def test_each_setting_has_its_own_undo(self):
        self._set('brightness', '80')
        self._set('power', 'off')
        self.assertEqual(self._undo('power')['after'], 'on')
        self.assertEqual(self._undo('brightness')['after'], 50)

    def test_one_light_never_undoes_with_the_value_of_another(self):
        registry = self.ctx.fabric_registry
        other = registry.upsert([Identifier('mdns_instance', 'light-2', True)], category='iot', label='Other', observations=[])
        registry.devices[other].setdefault('endpoints', {})['_esphomelib._tcp'] = '192.0.2.51:6053'
        self._set('brightness', '80')
        self.assertIn('NOTHING_TO_UNDO', ' '.join(self._undo('brightness', key=other)['errors']))
        self.assertEqual(self._undo('brightness')['after'], 50)

    def test_a_refused_or_ignored_change_keeps_the_earlier_undo(self):
        self._set('brightness', '80')
        self.assertEqual(self._set('brightness', '101')['state'], 'BLOCKED')
        self.emulator.drop_writes = True
        self.assertNotEqual(self._set('brightness', '10')['state'], 'VERIFIED')
        self.assertNotEqual(self._undo('brightness')['state'], 'REVERTED')     # the light ignores the restore too
        self.emulator.drop_writes = False
        self.assertEqual(self._undo('brightness')['after'], 50)


class DefaultDiscovery(unittest.TestCase):
    """`bounded_discovery` replaces the graph: its default run must keep the controls of an ESPHome light."""

    def _discover(self, params):
        """Run it on one announced light, with no configured adapter. Returns the context and the hosts it asked."""
        announced = {'status': 'OK', 'packets': 1, 'instances': [{
            'service': '_esphomelib._tcp', 'instance': 'lamp', 'host': 'lamp.local', 'category': 'iot',
            'addresses': ['192.168.1.50'], 'port': 6053, 'txt': {}}]}
        asked = []

        def transport(host, *args, **kwargs):
            asked.append(host)
            return EsphomeLightEmulator()

        ctx = _context(Registry(), {'ssdp_discover': lambda: {'status': 'OK', 'devices': []}})
        run = functools.partial(discovery.run, mdns_fn=lambda timeout: announced)
        with mock.patch.object(discovery, 'run', run), mock.patch.object(esphome_light, 'EsphomeLightTransport', transport):
            receipt = ctx.runtime_executor.execute('bounded_discovery', 'fabric', params)
        self.assertEqual(receipt['state'], 'VERIFIED', receipt['errors'])
        return ctx, asked

    def test_default_run_publishes_the_controls_of_an_esphome_light(self):
        ctx, asked = self._discover({})
        self.assertEqual(asked, ['192.168.1.50'])
        self.assertEqual(_descriptor(ctx).operations, ('esphome_light_setting', 'esphome_light_undo'))

    def test_a_run_limited_to_other_providers_never_contacts_the_light(self):
        ctx, asked = self._discover({'providers': ['mdns']})
        self.assertEqual(asked, [])
        self.assertEqual([d for d in describe(ctx.fabric_snapshot) if d.name == 'esphome_light_setting'], [])


class SpatialRole(unittest.TestCase):
    def test_demo_operator_policy_accepts_every_published_operation_with_consent_only(self):
        policy = SpatialRbacPolicy()
        for operation in _descriptor(_adapter_light()[0]).operations:
            with self.subTest(operation=operation):
                self.assertTrue(policy.can_execute_primitive('DEMO_OPERATOR', operation, consent=True).allowed)
                self.assertFalse(policy.can_execute_primitive('DEMO_OPERATOR', operation).allowed)
                self.assertFalse(policy.can_execute_primitive('VIEWER', operation, consent=True).allowed)


if __name__ == '__main__':
    unittest.main()
