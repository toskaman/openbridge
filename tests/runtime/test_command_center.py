"""Command Center P0 (SIMULATED_VERIFIED: intent/registry/router/connected-AI unit tests, fake transports)."""
import os
import tempfile
import unittest

_PRIOR_PROVIDERS = None


def setUpModule():
    # Hermetic: never read the owner's real connected-AI file.
    global _PRIOR_PROVIDERS
    _PRIOR_PROVIDERS = os.environ.get('OPENBRIDGE_AI_PROVIDERS')
    os.environ['OPENBRIDGE_AI_PROVIDERS'] = os.path.join(tempfile.mkdtemp(), 'none.json')


def tearDownModule():
    if _PRIOR_PROVIDERS is None:
        os.environ.pop('OPENBRIDGE_AI_PROVIDERS', None)
    else:
        os.environ['OPENBRIDGE_AI_PROVIDERS'] = _PRIOR_PROVIDERS

from src.runtime.intent import (
    INTENT_VERSION, new_intent, validate_intent, IntentError,
    STATUS, RISK, LANGS,
)


def draft(**kw):
    d = {'intent_id': 'int-abc123', 'version': 1, 'raw_text': 'Start my vacuum',
         'lang': 'en', 'outcome': None, 'targets': [], 'skill_id': None, 'params': {},
         'confidence': None, 'ambiguities': [], 'clarifying_question': None,
         'risk_level': 'low', 'status': 'draft',
         'provenance': {'parser': 'rules', 'model_id': None}}
    d.update(kw)
    return d


class IntentContract(unittest.TestCase):
    def test_version_constant_is_1(self):
        self.assertEqual(INTENT_VERSION, 1)

    def test_valid_draft_passes(self):
        self.assertEqual(validate_intent(draft()), [])

    def test_new_intent_builds_versioned_draft(self):
        d = new_intent('Allume mon aspirateur', 'fr')
        self.assertEqual(d['version'], 1)
        self.assertEqual(d['lang'], 'fr')
        self.assertEqual(d['status'], 'draft')
        self.assertTrue(d['intent_id'].startswith('int-'))
        self.assertEqual(validate_intent(d), [])

    def test_new_intent_rejects_bad_lang_and_empty_text(self):
        with self.assertRaises(IntentError):
            new_intent('hi', 'de')
        with self.assertRaises(IntentError):
            new_intent('   ', 'en')

    def test_validate_rejects_unknown_fields_and_bad_enums(self):
        d = draft(evil=True)
        self.assertTrue(any('evil' in e for e in validate_intent(d)))
        self.assertTrue(validate_intent(draft(lang='xx')))
        self.assertTrue(validate_intent(draft(status='magic')))
        self.assertTrue(validate_intent(draft(risk_level='extreme')))
        self.assertTrue(validate_intent(draft(confidence=2.0)))

    def test_resolved_intent_needs_skill_outcome_and_confidence(self):
        self.assertTrue(validate_intent(draft(status='resolved')))
        d = draft(status='resolved', skill_id='vacuum.start', outcome='start cleaning',
                  confidence=0.9, targets=[{'kind': 'device', 'ref': 'vacuum-1'}])
        self.assertEqual(validate_intent(d), [])

    def test_needs_clarification_requires_a_question(self):
        self.assertTrue(validate_intent(draft(status='needs_clarification')))
        d = draft(status='needs_clarification', clarifying_question='Power on or start cleaning?',
                  ambiguities=['power vs clean'])
        self.assertEqual(validate_intent(d), [])

    def test_status_risk_lang_vocabularies(self):
        self.assertIn('escalation_required', STATUS)
        self.assertIn('unsupported', STATUS)
        self.assertEqual(RISK, ('low', 'medium', 'high'))
        self.assertEqual(LANGS, ('en', 'fr'))


class SkillRegistry(unittest.TestCase):
    def test_b2_skills_are_registered_with_contracts(self):
        from src.runtime.skills import get, validate_contract
        for sid in ('ble_scan_room', 'device_facts', 'tv_volume_set', 'tv_volume_step'):
            c = get(sid)
            self.assertIsNotNone(c, sid)
            self.assertEqual(validate_contract(c), [], sid)

    def test_vacuum_skills_exist_with_typed_commands(self):
        from src.runtime.skills import get, validate_contract
        c = get('vacuum.start')
        self.assertIsNotNone(c)
        self.assertEqual(c['primitive_id'], 'tuya_command')
        self.assertEqual(c['params'], {'command': 'start'})
        self.assertEqual(validate_contract(c), [])
        self.assertIsNotNone(get('vacuum.pause'))
        self.assertIsNotNone(get('vacuum.dock'))
        for sid, cmd in (('vacuum.seek', 'seek'), ('vacuum.empty_dust', 'empty_dust')):
            s = get(sid)
            self.assertIsNotNone(s, sid)
            self.assertEqual(s['primitive_id'], 'tuya_command', sid)
            self.assertEqual(s['params'], {'command': cmd}, sid)
            self.assertEqual(validate_contract(s), [], sid)

    def test_verification_status_is_honest(self):
        from src.runtime.skills import get, VERIFICATION
        self.assertIn(get('ble_scan_room')['verification'], VERIFICATION)
        self.assertIn(get('vacuum.start')['verification'], VERIFICATION)
        # Nothing may claim verified_physical without a cited receipt.
        self.assertNotEqual(get('vacuum.start')['verification'], 'verified_physical')

    def test_match_finds_skills_by_keyword(self):
        from src.runtime.skills import match
        self.assertIn('vacuum.start', [c['skill_id'] for c in match('vacuum')])
        self.assertIn('ble_scan_room', [c['skill_id'] for c in match('bluetooth')])
        self.assertEqual(match('teleport'), [])

    def test_unknown_or_unavailable_never_resolves(self):
        from src.runtime.skills import resolve, SkillError
        with self.assertRaises(SkillError):
            resolve('does.not.exist', {})
        with self.assertRaises(SkillError):
            resolve('screens.off', {})


class FakeTransport:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []
        self.last_ok = None

    def ready(self):
        return True

    def __call__(self, prompt):
        self.calls.append(prompt)
        if self.error:
            raise self.error
        return self.reply


def openai_response(content, model='my-model'):
    return {'id': 'req-1', 'model': model,
            'usage': {'prompt_tokens': 100, 'completion_tokens': 50},
            'choices': [{'message': {'content': content}}]}


def good_reply():
    return {'outcome': 'start cleaning', 'skill_id': 'vacuum.start',
            'targets': [{'kind': 'device', 'ref': 'vacuum-1'}],
            'params': {}, 'confidence': 0.9, 'ambiguities': [],
            'clarifying_question': None}


class NLRouter(unittest.TestCase):
    def test_tier_table_matches_runtime_manifest(self):
        import json
        from src.runtime.nl_router import TIERS
        manifest = json.load(open('config/runtime_models.json', encoding='utf-8'))
        declared = {(e['model_id'], e['endpoint']) for e in manifest['model_calls']}
        self.assertEqual(set(TIERS), {'low', 'medium'})  # no paid tier is built in
        for quality in ('low', 'medium'):
            self.assertIn(TIERS[quality], declared, quality)

    def test_valid_local_reply_resolves_intent(self):
        from src.runtime.nl_router import parse
        d = parse('Start my vacuum', 'en', 'low', FakeTransport(good_reply()), None)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['skill_id'], 'vacuum.start')
        self.assertEqual(d['provenance']['parser'], 'local')

    def test_unknown_skill_is_unsupported_never_invented(self):
        from src.runtime.nl_router import parse
        r = good_reply(); r['skill_id'] = 'teleport.home'
        d = parse('Beam me home', 'en', 'low', FakeTransport(r), None)
        self.assertEqual(d['status'], 'unsupported')

    def test_low_confidence_escalates(self):
        from src.runtime.nl_router import parse
        r = good_reply(); r['confidence'] = 0.2
        d = parse('maybe vacuum?', 'en', 'low', FakeTransport(r), None)
        self.assertEqual(d['status'], 'escalation_required')

    def test_transport_failure_escalates_without_raising(self):
        from src.runtime.nl_router import parse, TransportError
        d = parse('Start my vacuum', 'en', 'low', FakeTransport(error=TransportError('down')), None)
        self.assertEqual(d['status'], 'escalation_required')

    def test_auto_stays_local_without_cloud_consent(self):
        from src.runtime.nl_router import parse, TransportError
        cloud = FakeTransport(good_reply())
        d = parse('Start my vacuum', 'en', 'auto',
                  FakeTransport(error=TransportError('down')), cloud, cloud_allowed=False)
        self.assertEqual(d['status'], 'escalation_required')
        self.assertEqual(cloud.calls, [])
        self.assertTrue(any('connected ai' in a.lower() for a in d['ambiguities']))

    def test_auto_uses_cloud_only_with_consent(self):
        from src.runtime.nl_router import parse, TransportError
        d = parse('Start my vacuum', 'en', 'auto',
                  FakeTransport(error=TransportError('down')),
                  FakeTransport(good_reply()), cloud_allowed=True)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['provenance']['parser'], 'cloud')

    def test_explicit_medium_uses_medium_transport(self):
        from src.runtime.nl_router import parse, TIERS
        low, medium = FakeTransport(good_reply()), FakeTransport(good_reply())
        d = parse('Start my vacuum', 'en', 'medium', low, None, medium)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['provenance']['model_id'], TIERS['medium'][0])
        self.assertEqual(d['provenance']['model_id'], 'muse-glimmer:30b-q4_K_M')
        self.assertEqual(len(medium.calls), 1)
        self.assertEqual(low.calls, [])

    def test_model_abstention_with_unique_keyword_hit_resolves(self):
        from src.runtime.nl_router import parse
        r = good_reply(); r['skill_id'] = None; r['confidence'] = 0.0
        r['clarifying_question'] = None
        d = parse('Start my vacuum', 'en', 'low', FakeTransport(r), None)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['skill_id'], 'vacuum.start')
        self.assertTrue(any('deterministic' in a for a in d['ambiguities']))

    def test_model_abstention_without_unique_hit_stays_unsupported(self):
        from src.runtime.nl_router import parse
        r = good_reply(); r['skill_id'] = None; r['confidence'] = 0.0
        r['clarifying_question'] = None; r['outcome'] = 'do the thing'
        d = parse('Do the thing', 'en', 'low', FakeTransport(r), None)
        self.assertEqual(d['status'], 'unsupported')

    def test_prompt_carries_catalog_and_text_without_secrets(self):
        from src.runtime.nl_router import build_prompt
        p = build_prompt('Démarre mon aspirateur', 'fr')
        self.assertIn('Démarre mon aspirateur', p)
        self.assertIn('vacuum.start', p)
        self.assertIn('ble_scan_room', p)
        self.assertNotIn('Bearer', p)
        self.assertNotIn('sk-', p)

    def test_prompt_exposes_keywords_and_app_launch_example(self):
        from src.runtime.nl_router import build_prompt
        p = build_prompt('Open YouTube on the TV', 'en')
        # Curated keywords are visible to the model (else small models cannot
        # map verbs like open/watch to app_launch; observed live, Llama 3B).
        self.assertIn('words: youtube, launch, open', p)
        self.assertIn('"skill_id": "app_launch"', p)
        self.assertIn('Book me a flight to Paris', p)
        self.assertIn('Turn the vacuum on and off', p)

    def test_prompt_prefers_resolving_with_direct_examples(self):
        from src.runtime.nl_router import build_prompt
        p = build_prompt('How many devices are online', 'en')
        self.assertIn('fabric.status', p)
        # Direct-resolution examples must outnumber the clarification example,
        # else small models over-ask (observed live with Llama 3B).
        self.assertGreater(p.count('"confidence": 0.9'), p.count('clarifying_question": "'))

    def test_top_k_prompt_shrinks_catalog_and_supports_full_fallback(self):
        from src.runtime.nl_router import build_prompt, select_top_k_skills
        from src.runtime import skills as S
        all_count = len(S.all_skills())
        top10 = select_top_k_skills('Baisse le volume de la télé', k=10)
        self.assertEqual(len(top10), min(10, all_count))
        self.assertIn('tv_volume_step', [c['skill_id'] for c in top10])

        p_topk = build_prompt('Baisse le volume de la télé', 'fr', top_k=10)
        p_full = build_prompt('Baisse le volume de la télé', 'fr', top_k=None)
        p_zero = build_prompt('Baisse le volume de la télé', 'fr', top_k=0)
        self.assertEqual(p_full, p_zero)
        self.assertLess(len(p_topk), len(p_full))
        self.assertIn('tv_volume_step', p_topk)

    def test_composed_multi_action_json_reply_resolves(self):
        from src.runtime.nl_router import parse
        composed = {
            'outcome': 'turn on salon light and lower TV volume',
            'skill_id': 'home.turn_on',
            'targets': [{'kind': 'device', 'ref': 'light_salon'}],
            'params': {},
            'actions': [
                {'skill_id': 'home.turn_on', 'targets': [{'kind': 'device', 'ref': 'light_salon'}], 'params': {}},
                {'skill_id': 'tv_volume_step', 'targets': [{'kind': 'device', 'ref': 'tv-1'}], 'params': {'direction': 'down'}},
            ],
            'confidence': 0.92,
            'ambiguities': [],
            'clarifying_question': None,
        }
        d = parse('Allume la lumière du salon et baisse le volume de la télé', 'fr', 'low',
                  FakeTransport(composed), None)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['skill_id'], 'home.turn_on')
        self.assertIn('actions', d)
        self.assertEqual([a['skill_id'] for a in d['actions']], ['home.turn_on', 'tv_volume_step'])
        self.assertEqual(d['actions'][1]['params'], {'direction': 'down'})

    def test_ollama_transport_supports_native_tool_calls_single_and_composed(self):
        import json
        from src.runtime.nl_router import OllamaIntentTransport, build_ollama_tools, parse
        seen = []

        def fake_chat(payload):
            seen.append(payload)
            return {
                'model': 'qwen3:8b',
                'done': True,
                'done_reason': 'tool_calls',
                'prompt_eval_count': 42,
                'eval_count': 18,
                'message': {
                    'role': 'assistant',
                    'content': '',
                    'tool_calls': [
                        {'function': {'name': 'home.turn_on', 'arguments': {'target': 'light_salon'}}},
                        {'function': {'name': 'tv_volume_step',
                                      'arguments': json.dumps({'target': 'tv-1', 'direction': 'down'})}},
                    ],
                },
            }

        tools = build_ollama_tools()
        t = OllamaIntentTransport('qwen3:8b', 'http://127.0.0.1:11434',
                                  catalog=lambda: {'models': [{'name': 'qwen3:8b'}]},
                                  chat=fake_chat, tools=tools)
        d = parse('Allume la lumière du salon et baisse le volume de la télé', 'fr', 'medium', None, None, t)
        self.assertTrue(seen[0].get('tools'))
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual([a['skill_id'] for a in d['actions']], ['home.turn_on', 'tv_volume_step'])
        self.assertEqual(d['actions'][1]['params'], {'direction': 'down'})


def vacuum_intent(**kw):
    d = draft(status='resolved', skill_id='vacuum.start', outcome='start cleaning',
              confidence=0.9, targets=[{'kind': 'device', 'ref': 'vacuum'}])
    d.update(kw)
    return d


def youtube_intent(**kw):
    d = draft(status='resolved', skill_id='app_launch',
              outcome='open youtube on tv', confidence=0.9,
              targets=[{'kind': 'device', 'ref': 'tv'}],
              params={'package': 'com.google.android.youtube.tv'})
    d.update(kw)
    return d


def fake_devices():
    return {'dev-vac1': {'key': 'dev-vac1', 'category': 'vacuum', 'label': 'Roborock'},
            'dev-tv1': {'key': 'dev-tv1', 'category': 'tv', 'label': 'Living room TV'}}


class FakeRouter:
    def __init__(self):
        self.calls = []

    def skill_routes(self, skill_id, target=None):
        self.calls.append(('routes', skill_id, target))
        return {'selected_route_id': 'rt-1', 'routes': []}

    def arm(self, body, actor='owner', invocation_id=None):
        self.calls.append(('arm', body))
        return {'invocation_id': 'inv-1', 'route_id': 'rt-1', 'lease_id': 'ls-1',
                'graph_revision': {'seq': 1}}

    def invoke(self, body, actor='owner'):
        self.calls.append(('invoke', body))
        return {'state': 'VERIFIED', 'transaction_id': 'tx-1'}


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, primitive_id, device_key, params, consent=False):
        self.calls.append((primitive_id, device_key, params, consent))
        return {'state': 'VERIFIED', 'transaction_id': 'tx-9'}


class FakeServer:
    def __init__(self):
        from types import SimpleNamespace
        self.reg = SimpleNamespace(devices=fake_devices())
        self.skill_router = FakeRouter()
        self.runtime_executor = FakeExecutor()
        self.fabric_registry = self.reg


class CommandService(unittest.TestCase):
    def test_resolve_exact_label_and_single_category(self):
        from src.runtime.command import resolve_targets
        self.assertEqual(resolve_targets([{'kind': 'device', 'ref': 'Roborock'}], fake_devices()),
                         ['dev-vac1'])
        self.assertEqual(resolve_targets([{'kind': 'device', 'ref': 'vacuum'}], fake_devices()),
                         ['dev-vac1'])

    def test_resolve_rejects_missing_and_ambiguous(self):
        from src.runtime.command import resolve_targets, CommandError
        with self.assertRaises(CommandError):
            resolve_targets([{'kind': 'device', 'ref': 'toaster'}], fake_devices())
        devs = dict(fake_devices())
        devs['dev-tv2'] = {'key': 'dev-tv2', 'category': 'tv', 'label': 'TV'}
        with self.assertRaises(CommandError):
            resolve_targets([{'kind': 'device', 'ref': 'tv'}], devs)

    def test_resolve_prefers_actionable_view_over_duplicate(self):
        from src.runtime.command import resolve_targets, CommandError
        # Live discovery reports one TV via several protocols (adb handle row
        # + UPnP view-only row). The view-only row can never dispatch, so it
        # must not force a 409; two ACTIONABLE rows still must refuse.
        devs = dict(fake_devices())
        devs['dev-tv1'] = dict(devs['dev-tv1'], handles={'WIFI': 'h1'})
        devs['dev-tv2'] = {'key': 'dev-tv2', 'category': 'tv', 'label': 'TV'}
        self.assertEqual(resolve_targets([{'kind': 'device', 'ref': 'tv'}], devs),
                         ['dev-tv1'])
        devs['dev-tv2'] = dict(devs['dev-tv2'], endpoints={'cast': ('192.168.1.99', 8009)})
        with self.assertRaises(CommandError):
            resolve_targets([{'kind': 'device', 'ref': 'tv'}], devs)

    def test_resolve_explains_duplicate_views(self):
        from src.runtime.command import resolve_targets_ex
        devs = dict(fake_devices())
        devs['dev-tv1'] = dict(devs['dev-tv1'], handles={'WIFI': 'h1'},
                              weak={('ip', '192.168.1.15')},
                              identifiers=[{'kind': 'android_serial'}])
        devs['dev-tv2'] = {'key': 'dev-tv2', 'category': 'tv', 'label': 'TV',
                           'weak': {('ip', '192.168.1.15')},
                           'identifiers': [{'kind': 'upnp_udn'}]}
        keys, trace = resolve_targets_ex([{'kind': 'device', 'ref': 'tv'}], devs)
        self.assertEqual(keys, ['dev-tv1'])
        self.assertEqual(trace[0]['rule'], 'actionable-tiebreak')
        self.assertEqual(trace[0]['winner'], 'dev-tv1')
        cands = {c['key']: c for c in trace[0]['candidates']}
        self.assertEqual(sorted(cands), ['dev-tv1', 'dev-tv2'])
        self.assertTrue(cands['dev-tv1']['actionable'])
        self.assertFalse(cands['dev-tv2']['actionable'])
        self.assertEqual(cands['dev-tv1']['via'], ['WIFI'])
        # Identity explanation: same weak IP, disjoint strong-id families.
        self.assertEqual(cands['dev-tv1']['weak_ips'], ['192.168.1.15'])
        self.assertEqual(cands['dev-tv2']['weak_ips'], ['192.168.1.15'])
        self.assertEqual(cands['dev-tv1']['id_kinds'], ['android_serial'])
        self.assertEqual(cands['dev-tv2']['id_kinds'], ['upnp_udn'])

    def test_approve_preview_carries_target_trace(self):
        from src.runtime.command import approve
        srv = FakeServer()
        srv.reg.devices['dev-tv1'] = dict(srv.reg.devices['dev-tv1'], handles={'WIFI': 'h1'})
        srv.reg.devices['dev-tv2'] = {'key': 'dev-tv2', 'category': 'tv', 'label': 'TV'}
        prev = approve(srv, youtube_intent())
        self.assertEqual(prev['device_keys'], ['dev-tv1'])
        self.assertEqual(prev['target_trace'][0]['rule'], 'actionable-tiebreak')

    def test_ollama_transport_parses_strict_json(self):
        from src.runtime.nl_router import OllamaIntentTransport, TransportError
        t = OllamaIntentTransport(
            'llama3.2:3b-instruct-q4_K_M', 'http://127.0.0.1:11434',
            catalog=lambda: {'models': [{'name': 'llama3.2:3b-instruct-q4_K_M',
                                          'digest': 'sha256:a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72'}]},
            chat=lambda p: {'model': 'llama3.2:3b-instruct-q4_K_M', 'done': True, 'done_reason': 'stop',
                            'message': {'content': '{"a": 1}'}, 'prompt_eval_count': 10, 'eval_count': 5})
        self.assertTrue(t.ready())
        self.assertEqual(t('prompt'), {'a': 1})
        bad = OllamaIntentTransport('m', 'e', catalog=lambda: {}, chat=lambda p: {'model': 'evil'})
        with self.assertRaises(TransportError):
            bad('prompt')

    def test_ollama_transport_keeps_model_warm(self):
        # N3: keep_alive 10m keeps llama resident between demo commands (~7s reload saved).
        from src.runtime.nl_router import OllamaIntentTransport
        seen = []
        def chat(p):
            seen.append(p)
            return {'model': 'llama3.2:3b-instruct-q4_K_M', 'done': True, 'done_reason': 'stop',
                    'message': {'content': '{"a": 1}'}, 'prompt_eval_count': 10, 'eval_count': 5}
        t = OllamaIntentTransport('llama3.2:3b-instruct-q4_K_M', 'http://127.0.0.1:11434',
                                  catalog=lambda: {'models': []}, chat=chat)
        t('prompt')
        self.assertEqual(seen[0]['keep_alive'], '10m')

    def test_ollama_transport_ready_is_cached_briefly(self):
        # ready() hits /api/tags every call (up to 3 s when the endpoint is
        # dead); PreferredTransport calls it twice per parse. A short cache
        # keeps repeated parses from paying it again.
        from src.runtime.nl_router import OllamaIntentTransport
        calls = []
        def catalog():
            calls.append(1)
            return {'models': [{'name': 'm1', 'digest': 'd1'}]}
        t = OllamaIntentTransport('m1', 'http://127.0.0.1:9', digest='d1',
                                  catalog=catalog, chat=lambda p: {})
        self.assertTrue(t.ready())
        self.assertTrue(t.ready())
        self.assertEqual(len(calls), 1)

    def test_approve_execute_app_launch_dispatches_once(self):
        # W1-005 dispatch proof: the registered app_launch intent
        # previews, fingerprints, arms and invokes exactly once.
        from src.runtime.command import approve, execute
        srv = FakeServer()
        prev = approve(srv, youtube_intent())
        self.assertEqual(prev['device_keys'], ['dev-tv1'])
        self.assertEqual(prev['primitive_id'], 'b2:app_launch')
        rc = execute(srv, youtube_intent(), consent=True, preview=prev)
        kinds = [c[0] for c in srv.skill_router.calls]
        self.assertIn('arm', kinds)
        self.assertIn('invoke', kinds)
        self.assertEqual(rc['transaction_id'], 'tx-1')

    def test_approve_previews_without_dispatch(self):
        from src.runtime.command import approve
        srv = FakeServer()
        prev = approve(srv, vacuum_intent())
        self.assertEqual(prev['device_keys'], ['dev-vac1'])
        self.assertEqual(prev['primitive_id'], 'tuya_command')
        self.assertEqual(srv.runtime_executor.calls, [])

    def test_approve_rejects_unresolved_intent(self):
        from src.runtime.command import approve, CommandError
        with self.assertRaises(CommandError):
            approve(FakeServer(), draft(status='unsupported'))

    def test_execute_needs_consent_and_dispatches_once(self):
        from src.runtime.command import approve, execute, CommandError
        srv = FakeServer()
        with self.assertRaises(CommandError):
            execute(srv, vacuum_intent(), consent=False)
        prev = approve(srv, vacuum_intent())
        rc = execute(srv, vacuum_intent(), consent=True, preview=prev)
        self.assertEqual(rc['transaction_id'], 'tx-9')
        self.assertEqual(len(srv.runtime_executor.calls), 1)
        self.assertTrue(srv.runtime_executor.calls[0][3])

    def test_execute_reresolves_fresh_targets(self):
        from src.runtime.command import approve, execute, CommandError
        srv = FakeServer()
        prev = approve(srv, vacuum_intent())
        srv.reg.devices = {}
        with self.assertRaises(CommandError):
            execute(srv, vacuum_intent(), consent=True, preview=prev)
        self.assertEqual(srv.runtime_executor.calls, [])

    def test_approve_binds_fingerprint_and_identity(self):
        import re
        from src.runtime.command import approve
        prev = approve(FakeServer(), vacuum_intent())
        self.assertTrue(re.fullmatch(r'[0-9a-f]{64}', prev['fingerprint']))
        self.assertEqual(prev['approved_targets'],
                         [{'key': 'dev-vac1', 'label': 'Roborock', 'category': 'vacuum'}])

    def test_execute_requires_matching_preview(self):
        from src.runtime.command import execute, CommandError
        with self.assertRaises(CommandError):
            execute(FakeServer(), vacuum_intent(), consent=True)

    def test_execute_refuses_reassigned_target(self):
        from src.runtime.command import approve, execute, CommandError
        srv = FakeServer()
        d = vacuum_intent(targets=[{'kind': 'device', 'ref': 'Roborock'}])
        prev = approve(srv, d)
        srv.reg.devices['dev-vac1']['label'] = 'Old vacuum'
        srv.reg.devices['dev-vac2'] = {'key': 'dev-vac2', 'category': 'vacuum', 'label': 'Roborock'}
        with self.assertRaises(CommandError) as cm:
            execute(srv, d, consent=True, preview=prev)
        self.assertEqual(cm.exception.status, 409)
        self.assertEqual(srv.runtime_executor.calls, [])

    def test_execute_refuses_swapped_skill(self):
        from src.runtime.command import approve, execute, CommandError
        srv = FakeServer()
        prev = approve(srv, vacuum_intent())
        d = vacuum_intent(); d['skill_id'] = 'vacuum.pause'
        with self.assertRaises(CommandError):
            execute(srv, d, consent=True, preview=prev)
        self.assertEqual(srv.runtime_executor.calls, [])

    def test_double_execute_returns_same_receipt(self):
        from src.runtime.command import approve, execute
        srv = FakeServer()
        d = vacuum_intent()
        prev = approve(srv, d)
        first = execute(srv, d, consent=True, preview=prev)
        second = execute(srv, d, consent=True, preview=prev)
        self.assertEqual(first['transaction_id'], second['transaction_id'])
        self.assertEqual(len(srv.runtime_executor.calls), 1)

    def test_new_intent_redispatches(self):
        from src.runtime.command import approve, execute
        srv = FakeServer()
        for iid in ('int-aaa', 'int-bbb'):
            d = vacuum_intent(intent_id=iid)
            execute(srv, d, consent=True, preview=approve(srv, d))
        self.assertEqual(len(srv.runtime_executor.calls), 2)

    def test_b2_path_dedups_arm_and_invoke(self):
        from src.runtime.command import approve, execute
        srv = FakeServer()
        d = draft(status='resolved', skill_id='ble_scan_room', outcome='scan nearby',
                  confidence=0.9, targets=[{'kind': 'device', 'ref': 'tv'}])
        prev = approve(srv, d)
        execute(srv, d, consent=True, preview=prev)
        execute(srv, d, consent=True, preview=prev)
        arms = [c for c in srv.skill_router.calls if c[0] == 'arm']
        invokes = [c for c in srv.skill_router.calls if c[0] == 'invoke']
        self.assertEqual(len(arms), 1)
        self.assertEqual(len(invokes), 1)


class _NoVault:
    available = False

    def get(self, name):
        return None


def provider_entry(**kw):
    e = {'name': 'lab', 'kind': 'openai', 'base_url': 'http://127.0.0.1:1234/v1', 'model': 'my-model'}
    e.update(kw)
    return e


def declared_providers(entry):
    from src.ai import custom_provider
    path = os.path.join(tempfile.mkdtemp(), 'ai_providers.json')
    custom_provider.add(entry, path=path)
    return path


class ConnectedAITransport(unittest.TestCase):
    """High tier = the AI the owner connected by hand (no paid model is built in)."""

    def test_valid_reply_parses_with_usage(self):
        import json
        from src.runtime.nl_router import CustomIntentTransport
        e, sent = provider_entry(), []
        def send(url, payload, headers, timeout):
            sent.append((url, payload, headers))
            return openai_response(json.dumps(good_reply()))
        t = CustomIntentTransport(e, send=send, vault=_NoVault(), providers_path=declared_providers(e))
        self.assertEqual(t('prompt'), good_reply())
        self.assertEqual(t.last_usage['usage']['prompt_tokens'], 100)
        self.assertEqual(t.last_usage['provider'], 'lab')
        self.assertEqual(t.execution, 'local')
        self.assertEqual(sent[0][0], 'http://127.0.0.1:1234/v1/chat/completions')
        self.assertEqual(sent[0][1]['model'], 'my-model')
        self.assertNotIn('Authorization', sent[0][2])

    def test_undeclared_provider_never_sends(self):
        from src.runtime.nl_router import CustomIntentTransport, TransportError
        sent = []
        t = CustomIntentTransport(provider_entry(), send=lambda *a: sent.append(a),
                                  vault=_NoVault(),
                                  providers_path=declared_providers(provider_entry(name='other', model='other')))
        with self.assertRaises(TransportError):
            t('prompt')
        self.assertEqual(sent, [])

    def test_non_json_reply_rejected(self):
        from src.runtime.nl_router import CustomIntentTransport, TransportError
        e = provider_entry()
        t = CustomIntentTransport(e, send=lambda *a: openai_response('sorry, I cannot'),
                                  vault=_NoVault(), providers_path=declared_providers(e))
        with self.assertRaises(TransportError):
            t('prompt')

    def test_remote_provider_is_flagged_remote(self):
        from src.runtime.nl_router import CustomIntentTransport
        t = CustomIntentTransport(provider_entry(base_url='https://llm.example.com/v1'),
                                  send=lambda *a: None, vault=_NoVault())
        self.assertEqual(t.execution, 'remote')

    def test_before_cloud_gate_blocks_without_calling(self):
        from src.runtime.nl_router import parse, TransportError
        def gate():
            raise TransportError('connected AI not authorized')
        cloud = FakeTransport(good_reply())
        d = parse('Start my vacuum', 'en', 'auto',
                  FakeTransport(error=TransportError('down')), cloud,
                  cloud_allowed=True, before_cloud=gate)
        self.assertEqual(d['status'], 'escalation_required')
        self.assertEqual(cloud.calls, [])

    def test_high_sends_cloud_at_most_once(self):
        # A non-terminal first reply from the connected AI must not trigger a second send.
        from src.runtime.nl_router import parse, TransportError
        gates = []
        bad = dict(good_reply(), targets=[], status='draft')
        for cloud in (FakeTransport(bad), FakeTransport(error=TransportError('down'))):
            gates.clear()
            parse('Start my vacuum', 'en', 'high', None, cloud, cloud_allowed=True,
                  before_cloud=lambda: gates.append(1))
            self.assertEqual(len(cloud.calls), 1)
            self.assertEqual(len(gates), 1)


def api_server():
    srv = FakeServer()
    srv.command_cloud_enabled = True
    srv.command_low = FakeTransport(good_reply())
    srv.command_medium = FakeTransport(good_reply())
    srv.command_cloud = None
    return srv


class ConnectedAIGate(unittest.TestCase):
    def test_high_without_connected_ai_is_409(self):
        from src.runtime.command import parse_request, CommandError
        with self.assertRaises(CommandError) as cm:
            parse_request(api_server(), {'text': 'Start my vacuum', 'quality': 'high', 'cloud_consent': True})
        self.assertEqual(cm.exception.status, 409)

    def test_kill_switch_blocks_high(self):
        from src.runtime.command import parse_request, CommandError
        srv = api_server()
        srv.command_cloud = FakeTransport(good_reply())
        srv.command_cloud_enabled = False
        with self.assertRaises(CommandError):
            parse_request(srv, {'text': 'Start my vacuum', 'quality': 'high', 'cloud_consent': True})
        self.assertEqual(srv.command_cloud.calls, [])

    def test_remote_ai_needs_consent_then_sends_once(self):
        from src.runtime.command import parse_request, CommandError
        srv = api_server()
        srv.command_cloud = FakeTransport(good_reply())
        with self.assertRaises(CommandError):
            parse_request(srv, {'text': 'Start my vacuum', 'quality': 'high'})
        out = parse_request(srv, {'text': 'Start my vacuum', 'quality': 'high', 'cloud_consent': True})
        self.assertEqual(out['intent']['status'], 'resolved')
        self.assertTrue(out['cloud_used'])
        self.assertIsNone(out['estimate_usd'])
        self.assertEqual(len(srv.command_cloud.calls), 1)

    def test_local_connected_ai_serves_auto_without_consent(self):
        import json
        from unittest import mock
        from src.ai import custom_provider
        from src.runtime.command import parse_request
        from src.runtime.nl_router import TransportError
        e = provider_entry()
        srv = api_server()
        srv.command_low = FakeTransport(error=TransportError('down'))
        srv.command_medium = FakeTransport(error=TransportError('down'))
        reply = openai_response(json.dumps(good_reply()))
        with mock.patch.dict(os.environ, {'OPENBRIDGE_AI_PROVIDERS': declared_providers(e)}), \
                mock.patch.object(custom_provider.ProviderTransport, '_http', lambda self, *a: reply), \
                mock.patch.object(custom_provider, 'api_key', lambda entry, vault=None: None):
            out = parse_request(srv, {'text': 'Start my vacuum', 'quality': 'auto'})
        self.assertEqual(out['intent']['status'], 'resolved')
        self.assertTrue(out['cloud_used'])
        self.assertEqual(out['provider'], 'lab')


class CommandAPI(unittest.TestCase):
    def test_tiers_reports_readiness(self):
        from src.runtime.api_v2 import get
        status, body = get(api_server(), '/api/v2/command/tiers', '')
        self.assertEqual(status, 200)
        self.assertTrue(body['low']['ready'])
        self.assertEqual(body['low']['model'], 'llama3.2:3b-instruct-q4_K_M')
        self.assertFalse(body['high']['configured'])
        self.assertIsNone(body['high']['provider'])
        self.assertIsNone(body['high']['estimate_usd'])  # OpenBridge bills nothing

    def test_tiers_reports_last_inference_outcome(self):
        from src.runtime.api_v2 import get
        srv = api_server()
        srv.command_low.last_ok = True
        srv.command_medium.last_ok = False
        _, body = get(srv, '/api/v2/command/tiers', '')
        self.assertEqual(body['low']['last_inference'], 'ok')
        self.assertEqual(body['medium']['last_inference'], 'failed')

    def test_ollama_transport_tracks_last_inference(self):
        from src.runtime.nl_router import OllamaIntentTransport, TransportError
        t = OllamaIntentTransport(
            'llama3.2:3b-instruct-q4_K_M', 'http://127.0.0.1:11434',
            catalog=lambda: {'models': [{'name': 'llama3.2:3b-instruct-q4_K_M'}]},
            chat=lambda p: {'model': 'llama3.2:3b-instruct-q4_K_M', 'done': True, 'done_reason': 'stop',
                            'message': {'content': '{"a": 1}'}, 'prompt_eval_count': 1, 'eval_count': 1})
        self.assertIsNone(t.last_ok)
        t('prompt')
        self.assertTrue(t.last_ok)
        bad = OllamaIntentTransport('m', 'e', catalog=lambda: {}, chat=lambda p: {'model': 'evil'})
        with self.assertRaises(TransportError):
            bad('prompt')
        self.assertFalse(bad.last_ok)

    def test_parse_returns_intent_and_estimate(self):
        from src.runtime.api_v2 import post
        status, body = post(api_server(), '/api/v2/command/parse',
                            {'text': 'Start my vacuum', 'lang': 'en', 'quality': 'low'})
        self.assertEqual(status, 200)
        self.assertEqual(body['intent']['status'], 'resolved')
        self.assertEqual(body['estimate_usd'], 0.0)

    def test_parse_rejects_bad_body(self):
        from src.runtime.api_v2 import post
        self.assertEqual(post(api_server(), '/api/v2/command/parse', {})[0], 400)
        self.assertEqual(post(api_server(), '/api/v2/command/parse', {'text': 'x' * 3000})[0], 400)
        self.assertEqual(post(api_server(), '/api/v2/command/parse', {'text': 'hi', 'quality': 'ultra'})[0], 400)

    def test_parse_high_without_consent_is_409(self):
        from src.runtime.api_v2 import post
        status, body = post(api_server(), '/api/v2/command/parse',
                            {'text': 'Start my vacuum', 'quality': 'high'})
        self.assertEqual(status, 409)

    def test_approve_and_execute_roundtrip(self):
        from src.runtime.api_v2 import post
        srv = api_server()
        status, prev = post(srv, '/api/v2/command/approve', {'intent': vacuum_intent()})
        self.assertEqual(status, 200)
        self.assertEqual(prev['device_keys'], ['dev-vac1'])
        self.assertEqual(srv.runtime_executor.calls, [])
        status, rc = post(srv, '/api/v2/command/execute',
                            {'intent': vacuum_intent(), 'consent': True, 'preview': prev})
        self.assertEqual(status, 200)
        self.assertEqual(rc['transaction_id'], 'tx-9')

    def test_execute_without_consent_is_400(self):
        from src.runtime.api_v2 import post
        status, body = post(api_server(), '/api/v2/command/execute',
                            {'intent': vacuum_intent(), 'consent': False})
        self.assertEqual(status, 400)

    def test_approve_unknown_skill_is_400(self):
        from src.runtime.api_v2 import post
        d = vacuum_intent(); d['skill_id'] = 'nope.nope'
        self.assertEqual(post(api_server(), '/api/v2/command/approve', {'intent': d})[0], 400)

    def test_approve_without_registry_is_503(self):
        from src.runtime.api_v2 import post
        srv = api_server()
        srv.fabric_registry = None
        self.assertEqual(post(srv, '/api/v2/command/approve', {'intent': vacuum_intent()})[0], 503)


CMD_KEY = __import__('src.fabric.relay', fromlist=['derive_key']).derive_key('654321', 'rn', 'pn')


def cmd_report(*cmds):
    return {'commands': list(cmds)}


def good_cmd(rid='a' * 32):
    return {'request_id': rid, 'text': 'Start my vacuum', 'lang': 'en', 'quality': 'auto'}


class FakeCmdCompanion:
    """Mirrors RelayServer.java command ops: queues device-typed commands, shows reports."""

    def __init__(self, key):
        from src.fabric import relay as R
        self.R, self.key, self.seen = R, key, {}
        self.queue, self.reports = [], []

    def type(self, text, lang='en', quality='auto', rid=None):
        import secrets
        rid = rid or secrets.token_hex(16)
        self.queue.append({'request_id': rid, 'text': text, 'lang': lang, 'quality': quality})
        return rid

    def __call__(self, relay, message):
        R = self.R
        msg = R.verify(self.key, message, self.seen)
        params = {}
        if msg['op'] == 'get_commands':
            params, self.queue = {'commands': self.queue}, []
        elif msg['op'] == 'report_command':
            self.reports.append(msg['params'])
        import time
        t = int(time.time())
        reply = {'protocol': R.PROTOCOL, 'relay_id': msg['relay_id'], 'op': 'reply', 'params': params,
                 'nonce': 'r' + msg['nonce'], 'issued_at': t, 'expires_at': t + 30}
        return {**reply, 'mac': R.sign(self.key, reply)}


def cmd_server(companion=None, caps=('command_submit',)):
    from types import SimpleNamespace
    srv = api_server()
    comp = companion or FakeCmdCompanion(CMD_KEY)
    srv.relays = SimpleNamespace(relays={'r-phone': {'key': CMD_KEY, 'capabilities': list(caps),
                                                     'online': True, 'busy': False,
                                                     'send': comp, 'seen': {}}})
    return srv, comp


class CompanionChannel(unittest.TestCase):
    def test_validate_commands_accepts_and_drops(self):
        from src.fabric.relay import validate_commands
        bad_id = dict(good_cmd(), request_id='zzz')
        long_text = dict(good_cmd('b' * 32), text='x' * 501)
        out = validate_commands(cmd_report(good_cmd(), bad_id, long_text, 'junk'))
        self.assertEqual([c['request_id'] for c in out], ['a' * 32])

    def test_validate_commands_rejects_oversize_list(self):
        from src.fabric.relay import validate_commands, RelayError
        with self.assertRaises(RelayError):
            validate_commands(cmd_report(*[good_cmd('%032x' % i) for i in range(9)]))

    def test_report_command_params_validated(self):
        from src.fabric.relay import command, RelayError
        command(CMD_KEY, 'r-phone', 'report_command',
                {'request_id': 'a' * 32, 'status': 'resolved', 'text': 'ok'})
        with self.assertRaises(RelayError):
            command(CMD_KEY, 'r-phone', 'report_command',
                    {'request_id': 'bad', 'status': 'resolved', 'text': 'ok'})
        with self.assertRaises(RelayError):
            command(CMD_KEY, 'r-phone', 'report_command',
                    {'request_id': 'a' * 32, 'status': 'resolved', 'text': 'x' * 161})

    def test_poll_collects_parses_and_reports_local_only(self):
        from src.runtime.companion_commands import CompanionCommands
        srv, comp = cmd_server()
        rid = comp.type('Start my vacuum')
        cc = CompanionCommands(srv, low=FakeTransport(good_reply()), medium=FakeTransport(good_reply()))
        self.assertEqual(cc.poll_once(), 1)
        self.assertEqual(cc.pending[rid]['intent']['status'], 'resolved')
        self.assertEqual(cc.pending[rid]['intent']['provenance']['parser'], 'local')
        self.assertEqual(len(comp.reports), 1)
        self.assertEqual(comp.reports[0]['request_id'], rid)

    def test_duplicate_request_ignored(self):
        from src.runtime.companion_commands import CompanionCommands
        srv, comp = cmd_server()
        local = FakeTransport(good_reply())
        cc = CompanionCommands(srv, low=local, medium=local)
        rid = comp.type('Start my vacuum')
        cc.poll_once()
        comp.queue.append(dict(good_cmd(rid), text='Start my vacuum'))
        cc.poll_once()
        self.assertEqual(len(cc.pending), 1)
        self.assertEqual(len(local.calls), 1)

    def test_relay_without_capability_skipped(self):
        from src.runtime.companion_commands import CompanionCommands
        srv, comp = cmd_server(caps=('ble_scan',))
        comp.type('Start my vacuum')
        cc = CompanionCommands(srv, low=FakeTransport(good_reply()), medium=FakeTransport(good_reply()))
        self.assertEqual(cc.poll_once(), 0)
        self.assertEqual(cc.pending, {})

    def test_pending_bounded_fifo(self):
        from src.runtime.companion_commands import CompanionCommands, MAX_PENDING
        srv, comp = cmd_server()
        cc = CompanionCommands(srv, low=FakeTransport(good_reply()), medium=FakeTransport(good_reply()))
        first = comp.type('cmd one')
        cc.poll_once()
        for i in range(MAX_PENDING + 5):
            comp.type(f'cmd {i}')
            cc.poll_once()
        self.assertEqual(len(cc.pending), MAX_PENDING)
        self.assertNotIn(first, cc.pending)

    def test_generated_fabric_status_contract_validates(self):
        from src.runtime.skills import get, validate_contract
        c = get('fabric.status')
        self.assertIsNotNone(c)
        self.assertEqual(validate_contract(c), [])
        self.assertEqual(c['provenance'], 'meta_generated')
        self.assertTrue(c['idempotent'])
        self.assertEqual(c['risk_level'], 'low')

    def test_generated_fabric_status_summarizes(self):
        from src.runtime.fabric_status import summarize
        out = summarize(fake_devices(), {'r1': {'online': True, 'capabilities': {'ble_scan'}},
                                          'r2': {'online': False, 'capabilities': set()}})
        self.assertEqual(out['devices_total'], 2)
        self.assertEqual(out['by_category'], {'vacuum': 1, 'tv': 1})
        self.assertEqual(out['relays_total'], 2)
        self.assertEqual(out['relays_online'], 1)
        self.assertEqual(summarize({}, {})['devices_total'], 0)

    def test_generated_fabric_status_is_pure(self):
        import ast
        src = open('src/runtime/fabric_status.py', encoding='utf-8').read()
        tree = ast.parse(src)
        for node in ast.walk(tree):
            self.assertNotIsInstance(node, (ast.Import, ast.ImportFrom),
                                     'generated skill must be import-free pure code')
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, ('open', 'eval', 'exec', 'compile', '__import__'))

    def test_fabric_status_approves_without_device(self):
        from src.runtime.command import approve
        d = draft(status='resolved', skill_id='fabric.status', outcome='summarize fabric',
                  confidence=0.9, targets=[{'kind': 'category', 'ref': 'fabric'}])
        prev = approve(FakeServer(), d)
        self.assertEqual(prev['device_keys'], [])
        self.assertEqual(prev['approved_targets'], [])
        self.assertIn('fingerprint', prev)

    def test_fabric_status_executes_read_only(self):
        from src.runtime.command import approve, execute
        srv = FakeServer()
        d = draft(status='resolved', skill_id='fabric.status', outcome='summarize fabric',
                  confidence=0.9, targets=[{'kind': 'category', 'ref': 'fabric'}])
        rc = execute(srv, d, consent=True, preview=approve(srv, d))
        self.assertEqual(rc['state'], 'READ')
        self.assertEqual(rc['summary']['devices_total'], 2)
        self.assertEqual(rc['summary']['relays_total'], 0)

    def test_fabric_status_reads_empty_registry_zero_hardware(self):
        # Judge-C W1 golden path: a fresh machine (no devices, no relays)
        # still gets a READ summary, never PREVIEW_BLOCKED.
        from types import SimpleNamespace
        from src.runtime.command import approve, execute
        srv = SimpleNamespace(fabric_registry=SimpleNamespace(devices={}))
        d = draft(status='resolved', skill_id='fabric.status', outcome='summarize fabric',
                  confidence=0.9, targets=[{'kind': 'category', 'ref': 'fabric'}])
        rc = execute(srv, d, consent=True, preview=approve(srv, d))
        self.assertEqual(rc['state'], 'READ')
        self.assertEqual(rc['summary']['devices_total'], 0)
        self.assertEqual(rc['summary']['relays_total'], 0)

    def test_fallback_injects_fabric_target_when_empty(self):
        from src.runtime.nl_router import parse
        r = good_reply(); r['skill_id'] = None; r['confidence'] = 0.0
        r['clarifying_question'] = None; r['outcome'] = 'how many devices are online'
        r['targets'] = []
        d = parse('How many devices are online', 'en', 'low', FakeTransport(r), None)
        self.assertEqual(d['status'], 'resolved')
        self.assertEqual(d['skill_id'], 'fabric.status')
        self.assertEqual(d['targets'], [{'kind': 'category', 'ref': 'fabric'}])

    def test_local_model_down_uses_the_rules_not_the_router(self):
        import time
        from types import SimpleNamespace
        from src.runtime import command as C

        class NoRouter:
            @staticmethod
            def parse(*args, **kwargs):
                raise AssertionError('the router must not run while the local model is down')

        srv = SimpleNamespace(command_local_down_until=time.monotonic() + 60)
        doc = C._call_nl_parse(NoRouter, 'allume la lumière du salon', 'fr', 'low', None, None, None,
                               False, None, {}, None, server=srv)
        self.assertEqual(doc['status'], 'needs_clarification')
        self.assertTrue(doc['clarifying_question'])
        self.assertEqual(validate_intent(doc), [])

    def test_local_model_down_refuses_an_unsafe_action(self):
        import time
        from types import SimpleNamespace
        from src.runtime import command as C

        class NoRouter:
            @staticmethod
            def parse(*args, **kwargs):
                raise AssertionError('the router must not run while the local model is down')

        srv = SimpleNamespace(command_local_down_until=time.monotonic() + 60)
        doc = C._call_nl_parse(NoRouter, 'déverrouille la porte', 'fr', 'low', None, None, None,
                               False, None, {}, None, server=srv)
        self.assertEqual(doc['status'], 'unsupported')
        self.assertIn('confirmation manuelle', ' '.join(doc['ambiguities']))

    def test_a_failed_local_tier_is_remembered_for_a_minute(self):
        import time
        from types import SimpleNamespace
        from src.runtime import command as C, intent as I

        class Failing:
            @staticmethod
            def parse(text, lang, quality, low, cloud, medium, **kwargs):
                return dict(I.new_intent(text, lang), status='escalation_required',
                            ambiguities=['all local tiers failed'])

        srv = SimpleNamespace()
        doc = C._call_nl_parse(Failing, 'allume la lumière', 'fr', 'low', None, None, None,
                               False, None, {}, None, server=srv)
        self.assertEqual(doc['status'], 'escalation_required')
        self.assertGreater(srv.command_local_down_until, time.monotonic())

    def test_local_down_applies_when_cloud_present_but_not_allowed(self):
        # Drain/companion parses carry cloud_consent=False: a configured cloud
        # transport must not disable the local-down fast path (it took ~2 min
        # per miss, repeated, because `cloud is None` was the gate).
        import time
        from types import SimpleNamespace
        from src.runtime import command as C

        class NoRouter:
            @staticmethod
            def parse(*args, **kwargs):
                raise AssertionError('the router must not run while the local model is down')

        srv = SimpleNamespace(command_local_down_until=time.monotonic() + 60)
        doc = C._call_nl_parse(NoRouter, 'allume la lumière du salon', 'fr', 'low', None,
                               object(), None, False, None, {}, None, server=srv)
        self.assertEqual(doc['status'], 'needs_clarification')

    def test_low_tier_transports_have_bounded_chat_timeout(self):
        from types import SimpleNamespace
        from src.runtime import command as C
        t = C._low(SimpleNamespace())
        def leaves(one):
            if one is None:
                return []
            if not hasattr(one, 'preferred'):
                return [one]
            return leaves(one.preferred) + leaves(one.older) + leaves(one.fallback)

        transports = leaves(t)
        self.assertEqual(len(transports), 4)   # v6, v4 while v6 is absent, the public model on either port
        for one in transports:
            self.assertEqual(one.timeout, C.LOW_CHAT_TIMEOUT_S)
            self.assertLessEqual(one.timeout, 60)

    def test_api_lists_and_polls(self):
        from src.runtime.api_v2 import get
        srv, comp = cmd_server()
        comp.type('Start my vacuum')
        status, body = get(srv, '/api/v2/companion/commands', 'poll=1')
        self.assertEqual(status, 200)
        self.assertEqual(len(body['pending']), 1)
        self.assertEqual(body['pending'][0]['intent']['skill_id'], 'vacuum.start')
        status, body = get(srv, '/api/v2/companion/commands', '')
        self.assertEqual(len(body['pending']), 1)
