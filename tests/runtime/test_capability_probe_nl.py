"""capability_probe in the NL catalog: "teste ce que la TV sait faire" by voice, without breaking the fallback.

The probe already ran by itself after discovery (auto_probe); it is now a registered skill the command model
and the deterministic fallback can name. It is read-only (consent 'none'), so it is the one device skill for
which the rules may complete the device when the request names exactly one known device by kind. Two TVs,
or no TV, still ask instead of guessing. Every transport and router here is faked.
"""
import threading
import unittest
from types import SimpleNamespace

from src.runtime import command as CMD
from src.runtime import composer
from src.runtime import intent as I
from src.runtime import nl_router as N
from src.runtime import routing
from src.runtime import skills as S


class Transport:
    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def ready(self):
        return True

    def __call__(self, prompt):
        if self.error is not None:
            raise self.error
        return dict(self.reply)


def abstain(outcome, targets=()):
    return {'outcome': outcome, 'skill_id': None, 'targets': list(targets), 'params': {},
            'confidence': 0.0, 'ambiguities': [], 'clarifying_question': None}


ONE_TV = {'dev-tv1': {'key': 'dev-tv1', 'category': 'tv', 'label': 'Living room TV'},
          'dev-ph1': {'key': 'dev-ph1', 'category': 'phone', 'label': 'Pixel'},
          'dev-vac1': {'key': 'dev-vac1', 'category': 'vacuum', 'label': 'Roborock'}}
TWO_TVS = dict(ONE_TV, **{'dev-tv2': {'key': 'dev-tv2', 'category': 'tv', 'label': 'Bedroom TV'}})
VOICE = (('teste ce que la TV sait faire', 'fr'), ('test what the TV can do', 'en'),
         ('que sait faire la télé ?', 'fr'), ('what can the tv do?', 'en'),
         ('mesure ce que la télévision peut faire', 'fr'))


class SpyRouter:
    def __init__(self):
        self.calls = []

    def skill_routes(self, skill_id, target=None):
        self.calls.append(('routes', skill_id, target))
        return {'selected_route_id': 'rt-1', 'selection': {'rule': 'only'}, 'routes': []}

    def arm(self, body, actor='owner', invocation_id=None):
        self.calls.append(('arm', body))
        return {'invocation_id': 'inv-1', 'route_id': 'rt-1', 'lease_id': 'ls-1', 'graph_revision': {'seq': 1}}

    def invoke(self, body, actor='owner'):
        self.calls.append(('invoke', body))
        return {'state': 'VERIFIED', 'transaction_id': 'tx-1'}


class Registered(unittest.TestCase):
    def test_contract_matches_the_route(self):
        c = S.get('capability_probe')
        self.assertEqual(S.validate_contract(c), [])
        self.assertEqual(c['primitive_id'], 'b2:capability_probe')
        self.assertEqual(c['targets'], ['android'])
        self.assertEqual(c['param_names'], ())
        self.assertEqual(c['verification'], 'claimed')      # emulator evidence only: never verified_physical
        self.assertEqual(routing.SKILLS['capability_probe']['consent'], 'none')
        self.assertEqual(composer.SKILL_AUDIENCE['capability_probe'], 'android')
        with self.assertRaises(S.SkillError):
            S.resolve('capability_probe', {'value': 1})

    def test_prompt_lists_the_probe(self):
        self.assertIn('- capability_probe:', N.build_prompt('x', 'en'))


class Voice(unittest.TestCase):
    def test_model_abstains_with_the_tv_named(self):
        for text, lang in VOICE:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(abstain('what the tv can do',
                                                                  [{'kind': 'device', 'ref': 'tv'}])), None,
                              devices=ONE_TV)
                self.assertEqual((doc['status'], doc['skill_id']), ('resolved', 'capability_probe'), doc)

    def test_model_abstains_without_a_target_and_one_tv_exists(self):
        for text, lang in VOICE:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(abstain('probe')), None, devices=ONE_TV)
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertEqual(doc['targets'], [{'kind': 'device', 'ref': 'dev-tv1'}])

    def test_two_tvs_are_never_guessed(self):
        for text, lang in VOICE:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(abstain('probe')), None, devices=TWO_TVS)
                self.assertNotEqual(doc['status'], 'resolved')
                self.assertIsNone(N.read_only_rules(text, lang, TWO_TVS))

    def test_no_model_running_resolves_by_rule(self):
        doc = N.parse('teste ce que la TV sait faire', 'fr', 'low', Transport(error=N.TransportError('down')), None,
                      devices=ONE_TV)
        self.assertEqual((doc['status'], doc['skill_id'], doc['provenance']['parser']),
                         ('resolved', 'capability_probe', 'rules'))
        self.assertEqual(I.validate_intent(doc), [])

    def test_hesitation_guard_does_not_ask_about_the_tv_for_a_phone(self):
        reply = {'outcome': 'what the phone can do', 'skill_id': 'capability_probe',
                 'targets': [{'kind': 'device', 'ref': 'dev-ph1'}], 'params': {}, 'confidence': 0.9,
                 'ambiguities': [], 'clarifying_question': None}
        doc = N.parse('what can my phone do?', 'en', 'low', Transport(reply), None)
        self.assertEqual(doc['status'], 'resolved')

    def test_inference_is_reserved_to_read_only_skills(self):
        self.assertIsNone(N._infer_read_only_target('tv_sleep', 'eteins la tv', ONE_TV))
        self.assertIsNone(N._infer_read_only_target('app_launch', 'ouvre youtube sur la tv', ONE_TV))

    def test_existing_tv_requests_keep_their_skill(self):
        for text, outcome, sid in (('allume la tv', 'screen on', 'tv_wake'), ('eteins la tv', 'screen off', 'tv_sleep'),
                                   ('baisse le volume de la tv', 'turn tv volume down', 'tv_volume_step')):
            with self.subTest(text=text):
                doc = N.parse(text, 'fr', 'low', Transport(abstain(outcome, [{'kind': 'device', 'ref': 'tv-1'}])), None)
                self.assertEqual(doc['skill_id'], sid)

    def test_approve_and_execute_go_through_the_router(self):
        srv = SimpleNamespace(fabric_registry=SimpleNamespace(devices=ONE_TV), skill_router=SpyRouter(),
                              command_exec_lock=threading.Lock(), command_inflight={})
        doc = N.parse('teste ce que la TV sait faire', 'fr', 'low', Transport(abstain('probe')), None, devices=ONE_TV)
        prev = CMD.approve(srv, doc)
        self.assertEqual((prev['primitive_id'], prev['device_keys']), ('b2:capability_probe', ['dev-tv1']))
        rc = CMD.execute(srv, doc, consent=True, preview=prev)
        self.assertEqual(rc['state'], 'VERIFIED')
        invoke = [c for c in srv.skill_router.calls if c[0] == 'invoke'][0][1]
        self.assertEqual((invoke['skill_id'], invoke['target'], invoke['params']), ('capability_probe', 'dev-tv1', {}))


if __name__ == '__main__':
    unittest.main()
