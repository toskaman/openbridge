"""CLI ``ha soak`` against the loopback FakeHA harness. SIMULATED: no real Home Assistant.

Until now ``cmd_ha_soak`` had no dedicated test. This checks the consent gate, the entity
filter, the cycle loop and the exact-Undo accounting against the simulated Home Assistant
of tests/fabric/test_home_assistant.py, through a real Executor.
"""
import unittest
from types import SimpleNamespace

from src import cli
from src.adapters import home_assistant as HA
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry
from src.runtime.primitives import Executor
from tests.fabric import test_home_assistant as T


class HaSoak(T.Base):
    def setUp(self):
        super().setUp()
        self.reg, self.bridge = Registry(), self.ha()
        self.assertEqual(ingest_home_assistant(self.reg, self.bridge, b'salt')['status'], 'OK')
        self.keys = {d['ha_entity']: k for k, d in self.reg.devices.items() if d.get('ha_entity')}
        self.ex = Executor(SimpleNamespace(fabric_registry=self.reg, fabric_snapshot=self.reg.snapshot(),
                                           fabric_adapters=lambda p=None: {'home_assistant': self.bridge}))
        self.learner = SimpleNamespace(observe_receipt=lambda *a, **k: None,
                                       report=lambda: {'proven_actions': 0})

    def _args(self, **over):
        args = SimpleNamespace(consent='ALLOW', entity=['switch.coffee'], cycles=2, seed=7,
                               include_covers=False)
        for k, v in over.items():
            setattr(args, k, v)
        return args

    def _run(self, args):
        fabric = (self.bridge, self.reg, self.ex, self.learner, self.keys)
        original = cli._ha_fabric
        cli._ha_fabric = lambda a: fabric
        try:
            return cli.cmd_ha_soak(args)
        finally:
            cli._ha_fabric = original

    def test_consent_required_before_anything(self):
        # The gate must fire before the fabric is built: a check moved after _ha_fabric,
        # or one accepting a prefix ('ALLOW-REMOTE'), a case variant ('allow') or any
        # truthy flag (True), must fail here -- not merely raise a different error later.
        calls = []

        def stub(_a):
            calls.append(_a)
            return (self.bridge, self.reg, self.ex, self.learner, self.keys)

        original = cli._ha_fabric
        cli._ha_fabric = stub
        try:
            for bad in (None, 'ALLOW-REMOTE', 'allow', True):
                with self.subTest(consent=bad), self.assertRaises(cli.CliError) as e:
                    cli.cmd_ha_soak(self._args(consent=bad))
                self.assertIn('--consent ALLOW', str(e.exception))
                self.assertEqual(calls, [], 'fabric built despite refused consent %r' % (bad,))
        finally:
            cli._ha_fabric = original
        self.assertEqual(calls, [])

    def test_soak_cycles_verify_and_undo_exactly(self):
        # Expected volume is derived, not guessed: HA.actions_for on the harness's
        # initial switch.coffee state, with the soak's cover exclusion applied.
        args = self._args()
        self.assertIn('switch.coffee', self.keys)   # plan entries without a key are skipped uncounted
        actions_par_cycle = sum(1 for a in HA.actions_for(T.FakeHA.states['switch.coffee'])
                                if a not in ('open', 'close', 'stop') or args.include_covers)
        self.assertGreater(actions_par_cycle, 0)
        r = self._run(args)
        self.assertEqual(r['cycles'], 2)
        self.assertEqual(r['actions'], r['cycles'] * actions_par_cycle)
        self.assertEqual(r['undo_exact_pct'], 100.0, r)
        # Do not trust the percentage alone: the raw by_action counters must show
        # real undo attempts, every one of them exact, row by row and in total.
        undo_runs = sum(row['undo_runs'] for row in r['by_action'].values())
        undo_exact = sum(row['undo_exact'] for row in r['by_action'].values())
        self.assertGreater(undo_runs, 0)
        self.assertEqual(undo_exact, undo_runs)
        for row in r['by_action'].values():
            self.assertEqual(row['undo_exact'], row['undo_runs'], r['by_action'])
        self.assertEqual(T.FakeHA.states['switch.coffee']['state'], 'off')   # restored after every cycle

    def test_entity_filter_touches_only_the_listed_device(self):
        self._run(self._args(cycles=1))
        self.assertTrue(T.FakeHA.calls)
        self.assertTrue(all('switch.coffee' in str(c) for c in T.FakeHA.calls), T.FakeHA.calls[:3])

    def test_no_entity_list_soaks_every_controllable_device(self):
        # entity=None is "no filter" (the soak default), not "no device": a mutant
        # treating the empty set as a filter would plan zero actions. One unfiltered
        # cycle measured ~0.6 s on this harness, so it is kept rather than dropped.
        switch_actions = len(HA.actions_for(T.FakeHA.states['switch.coffee']))
        r = self._run(self._args(entity=None, cycles=1))
        self.assertEqual(r['cycles'], 1)
        self.assertGreater(r['actions'], switch_actions)   # strictly more than switch.coffee alone
        touched = {c[2].get('entity_id') for c in T.FakeHA.calls if isinstance(c[2], dict)}
        self.assertIn('switch.coffee', touched)
        self.assertGreaterEqual(len(touched), 3, touched)
        self.assertNotEqual(touched, {'switch.coffee'})


if __name__ == '__main__':
    unittest.main()
