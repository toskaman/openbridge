"""The model-driven UI path: skill ui.generate -> primitive ui_generate -> custom_ui.generate.

The command model may ask for a control screen. The skill is routed on the paired Companion (no device
link), the primitive builds the screen from the devices that have a ready route, and custom_ui checks every
control with the same rules as the editor. A dry run sends nothing; save: true stores a profile and the store
is read back. SIMULATED_VERIFIED: SimCompanion, no hardware.
"""
import tempfile
import unittest

from src.fabric.session import SessionJournal
from src.runtime import control_profiles as CP
from src.runtime import primitives as P
from src.runtime import route_contract as rc
from src.runtime import routing
from src.runtime import skills as S
from src.runtime.api_v2 import executor
from tests.interop.sim_companion import FleetServer, RID, SimCompanion


class UIGeneratePath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fs = FleetServer()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fs.server.session_journal = SessionJournal(cls.tmp.name + '/s.json')
        cls.companion = SimCompanion(cls.fs.server)
        cls.router = routing.Router(cls.fs.server)

    @classmethod
    def tearDownClass(cls):
        cls.fs.close()
        cls.tmp.cleanup()

    def run_primitive(self, **params):
        return executor(self.fs.server).execute('ui_generate', 'fabric', params, consent=True)

    def test_skill_and_primitive_agree(self):
        self.assertIn('ui_generate', routing.SKILLS)
        self.assertEqual(S.get('ui.generate')['primitive_id'], 'ui_generate')
        self.assertEqual(S.get('ui.generate')['param_names'], ('form_factor', 'name', 'save'))
        self.assertIn('ui_generate', P.PRIMITIVES)

    def test_route_for_the_screen_names_the_primitive(self):
        doc = self.router.skill_routes('ui_generate', 'fabric')
        self.assertEqual(rc.validate_doc(doc), [], doc)
        self.assertEqual(len(doc['routes']), 1, doc)
        route = doc['routes'][0]
        self.assertEqual(route['hops'][0]['device_key'], 'fabric')
        self.assertEqual(route['hops'][0]['primitive_id'], 'ui_generate')
        self.assertEqual(route['operation_id'], 'op:ui_generate')
        self.assertEqual(doc['selected_route_id'], route['route_id'])

    def test_dry_run_builds_a_screen_and_sends_nothing(self):
        out = self.run_primitive(form_factor='phone')
        self.assertEqual(out['state'], 'EXECUTED', out)
        self.assertIsNone(out['verified'])
        result = out['result']
        self.assertGreaterEqual(len(result['buttons']), 1)
        self.assertTrue(all(b['skill_id'] in routing.SKILLS for b in result['buttons']))
        self.assertTrue(all(0 < len(b['label']) <= CP.MAX_LABEL for b in result['buttons']))
        self.assertEqual(result['name'], 'My devices')
        self.assertEqual(self.companion.layouts, [])

    def test_save_stores_a_profile_and_reads_it_back(self):
        out = self.run_primitive(relay_id=RID, form_factor='watch', name='Watch panel', save=True)
        self.assertEqual(out['state'], 'EXECUTED', out)
        self.assertTrue(out['verified'], out)
        prof = out['result']['profile']
        stored = [p['id'] for p in CP._store(self.fs.server).screen(RID)['profiles']]
        self.assertIn(prof['id'], stored)
        self.assertEqual(prof['name'], 'Watch panel')

    def test_bad_form_factor_is_blocked(self):
        out = self.run_primitive(form_factor='toaster')
        self.assertEqual(out['state'], 'BLOCKED')
        self.assertIn('INVALID_PARAMS', ' '.join(out['errors']))

    def test_approve_then_execute_generates_the_screen(self):
        from src.runtime import command as CMD
        from src.runtime import intent as I
        doc = I.new_intent('make me a remote for my phone', 'en')
        doc.update(status='resolved', skill_id='ui.generate', params={},
                   targets=[{'kind': 'category', 'ref': 'fabric'}],
                   outcome='make me a remote', confidence=0.9, ambiguities=[])
        self.assertEqual(I.validate_intent(doc), [])
        prev = CMD.approve(self.fs.server, doc)
        self.assertEqual(prev['primitive_id'], 'ui_generate')
        self.assertEqual(prev['device_keys'], [])
        rc = CMD.execute(self.fs.server, doc, consent=True, preview=prev)
        self.assertEqual(rc['state'], 'EXECUTED', rc)
        self.assertGreaterEqual(len(rc['result']['buttons']), 1)
        self.assertEqual(self.companion.layouts, [])

    def test_arm_and_invoke_dispatch_the_primitive(self):
        doc = self.router.skill_routes('ui_generate', 'fabric')
        self.assertTrue(doc['selected_route_id'])
        body = {'skill_id': 'ui_generate', 'route_id': doc['selected_route_id'],
                'params': {'form_factor': 'tv'}, 'consent': True}
        lease = self.router.arm(body)
        rc = self.router.invoke({'invocation_id': lease['invocation_id'], 'route_id': lease['route_id'],
                                 'lease_id': lease['lease_id'], 'graph_revision': lease['graph_revision'],
                                 'skill_id': 'ui_generate', 'params': {'form_factor': 'tv'}, 'consent': True})
        self.assertEqual(rc['state'], 'EXECUTED', rc)
        self.assertGreaterEqual(len(rc['result']['buttons']), 1)

    def test_unknown_relay_is_blocked(self):
        out = self.run_primitive(relay_id='r-missing')
        self.assertEqual(out['state'], 'BLOCKED')
        self.assertIn('RELAY_UNAVAILABLE', ' '.join(out['errors']))


if __name__ == '__main__':
    unittest.main()
