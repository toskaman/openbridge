"""OpenBridge's own command model is the official one: tried first everywhere a request is understood,
digest-pinned, and replaced by the general Llama 3.2 3B (with honest provenance) when it is absent."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.ai import own_model, registry
from src.runtime import command as C
from src.runtime import nl_router as NR

ROOT = Path(__file__).resolve().parents[2]


def reply(sid='vacuum.start'):
    return {'outcome': 'start cleaning', 'skill_id': sid, 'targets': [{'kind': 'device', 'ref': 'vacuum'}],
            'params': {}, 'confidence': 0.9, 'ambiguities': [], 'clarifying_question': None}


class Fake:
    def __init__(self, model_id, ready=True, out=None, error=None):
        self.model_id, self.endpoint, self._ready, self.out, self.error = model_id, 'http://127.0.0.1:1', ready, out, error
        self.calls, self.last_ok = 0, None

    def ready(self):
        return self._ready

    def __call__(self, prompt):
        self.calls += 1
        if self.error:
            self.last_ok = False
            raise self.error
        self.last_ok = True
        return self.out


class Official(unittest.TestCase):
    def test_declared_in_the_runtime_manifest(self):
        self.assertIn((own_model.MODEL_ID, own_model.ENDPOINT), registry.load())
        manifest = json.loads((ROOT / 'config' / 'runtime_models.json').read_text(encoding='utf-8'))
        first = manifest['model_calls'][0]
        self.assertEqual((first['model_id'], first['manifest_digest']), (own_model.MODEL_ID, own_model.MODEL_DIGEST))
        self.assertIn('official', first['purpose'])

    def test_server_low_tier_prefers_the_own_model(self):
        t = C._low(SimpleNamespace())
        self.assertIsInstance(t, NR.PreferredTransport)
        self.assertEqual((t.preferred.model_id, t.preferred.digest), (own_model.MODEL_ID, own_model.MODEL_DIGEST))
        self.assertEqual(t.fallback.model_id, NR.TIERS['low'][0])


class Preferred(unittest.TestCase):
    def test_own_model_answers_and_is_named(self):
        own, gen = Fake(own_model.MODEL_ID, out=reply()), Fake('llama', out=reply('fabric.status'))
        d = NR.parse('Start my vacuum', 'en', 'low', NR.PreferredTransport(own, gen), None)
        self.assertEqual((d['skill_id'], d['provenance']['model_id']), ('vacuum.start', own_model.MODEL_ID))
        self.assertEqual(gen.calls, 0)

    def test_absent_own_model_falls_back_with_honest_provenance(self):
        own, gen = Fake(own_model.MODEL_ID, ready=False), Fake('llama', out=reply())
        d = NR.parse('Start my vacuum', 'en', 'low', NR.PreferredTransport(own, gen), None)
        self.assertEqual(d['provenance']['model_id'], 'llama')
        self.assertEqual(own.calls, 0)

    def test_failing_own_model_falls_back_once(self):
        own = Fake(own_model.MODEL_ID, error=NR.TransportError('bad shape'))
        gen = Fake('llama', out=reply())
        t = NR.PreferredTransport(own, gen)
        self.assertEqual(NR.parse('Start my vacuum', 'en', 'low', t, None)['status'], 'resolved')
        self.assertEqual((own.calls, gen.calls, t.answered_by), (1, 1, 'llama'))

    def test_both_down_is_an_escalation_never_a_guess(self):
        t = NR.PreferredTransport(Fake(own_model.MODEL_ID, ready=False), Fake('llama', error=NR.TransportError('down')))
        self.assertEqual(NR.parse('Start my vacuum', 'en', 'low', t, None)['status'], 'escalation_required')

    def test_tiers_report_official_and_fallback(self):
        own, gen = Fake(own_model.MODEL_ID, ready=False), Fake('llama')
        srv = SimpleNamespace(command_low=NR.PreferredTransport(own, gen), command_medium=Fake('glimmer', ready=False))
        low = C.tiers(srv)['low']
        self.assertEqual((low['model'], low['official'], low['official_ready'], low['ready']), (own_model.MODEL_ID, True, False, True))
        self.assertEqual(low['fallback']['model'], NR.TIERS['low'][0])


if __name__ == '__main__':
    unittest.main()


class Hesitation(unittest.TestCase):
    """« sors les poubelles » must never empty the vacuum's dust bin: a request that does not name the device is asked back."""

    def parse(self, text, lang, sid):
        return NR.parse(text, lang, 'low', Fake('m', out=reply(sid)), None)

    def test_chores_that_do_not_name_the_device_are_asked_back(self):
        for text, lang in (('sors les poubelles', 'fr'), ('vide la poubelle de la cuisine', 'fr'),
                           ('take the trash out', 'en'), ('empty the bin', 'en'), ('vide le lave-vaisselle', 'fr')):
            with self.subTest(text=text):
                d = self.parse(text, lang, 'vacuum.empty_dust')
                self.assertEqual(d['status'], 'needs_clarification')
                self.assertIn('robot aspirateur' if lang == 'fr' else 'robot vacuum', d['clarifying_question'])
                self.assertTrue(any('device not mentioned' in a for a in d['ambiguities']))

    def test_real_device_requests_go_through_even_with_typos(self):
        for text, lang, sid in (("vide le bac de l'aspirateur", 'fr', 'vacuum.empty_dust'), ("Vide l'asiprateur", 'fr', 'vacuum.empty_dust'),
                                ('lance le méange', 'fr', 'vacuum.start'), ('Run the self-empty', 'en', 'vacuum.empty_dust'),
                                ('Nettoie le sol', 'fr', 'vacuum.start'), ('turn up the telly', 'en', 'tv_volume_step')):
            with self.subTest(text=text):
                self.assertEqual(self.parse(text, lang, sid)['status'], 'resolved')

    def test_measured_on_the_training_generator(self):
        import sys
        sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))
        import make_dataset as V2
        train, test, novel, _, _ = V2.build(7)
        rows = [r for r in train + test + novel if (r['reply'].get('skill_id') or '').startswith(('vacuum.', 'tv_', 'app_'))]
        missed = [r['text'] for r in rows if not NR.mentions_device(NR._skill_family(r['reply']['skill_id']), r['text'])]
        self.assertLess(len(missed) / len(rows), 0.01, missed[:10])     # fewer than 1 % asked back (heavy typos)


class OwnModelV5Compatibility(unittest.TestCase):
    def test_v4_single_skill_reply_is_preserved(self):
        v4 = reply('vacuum.start')
        norm = own_model.normalize_reply(v4)
        self.assertEqual(norm['version'], 'v4')
        self.assertFalse(norm['is_composed'])
        self.assertEqual(norm['skill_id'], 'vacuum.start')
        self.assertEqual(len(norm['actions']), 1)
        self.assertEqual(norm['actions'][0]['skill_id'], 'vacuum.start')

    def test_v5_composed_actions_reply_is_supported(self):
        v5 = {
            'schema_version': 'v5',
            'outcome': 'dim lights and start vacuum',
            'actions': [
                {'skill_id': 'light.dim', 'targets': [{'kind': 'device', 'ref': 'salon'}], 'params': {'level': 25}},
                {'skill_id': 'vacuum.start', 'targets': [{'kind': 'device', 'ref': 'vacuum'}], 'params': {}},
            ],
            'confidence': 0.94,
            'ambiguities': [],
            'clarifying_question': None,
        }
        norm = own_model.normalize_reply(v5)
        self.assertEqual(norm['version'], 'v5')
        self.assertTrue(norm['is_composed'])
        self.assertTrue(own_model.is_composed(v5))
        self.assertEqual([a['skill_id'] for a in norm['actions']], ['light.dim', 'vacuum.start'])
        self.assertEqual(norm['skill_id'], 'light.dim')
        self.assertIn('v5', own_model.SUPPORTED_VERSIONS)
        self.assertIn(own_model.V5_MODEL_ID, own_model.names())


class TopKAndToolCalls(unittest.TestCase):
    def _sample_catalog(self, total=80):
        skills = {
            'tv_volume_step': {
                'targeted': True, 'reversibility': 'reversible', 'consent': 'none',
                'description': 'Step television audio volume up or down',
                'input': {'properties': {'direction': {'type': 'string', 'enum': ['up', 'down']}}},
            },
            'vacuum.start': {
                'targeted': True, 'reversibility': 'reversible', 'consent': 'none',
                'description': 'Start robot vacuum floor cleaning cycle',
                'input': {'properties': {'mode': {'type': 'string', 'enum': ['auto', 'quiet', 'turbo']}}},
            },
            'light.dim': {
                'targeted': True, 'reversibility': 'reversible', 'consent': 'none',
                'description': 'Adjust lamp brightness level',
                'input': {'properties': {'level': {'type': 'integer'}}},
            },
        }
        for i in range(total - len(skills)):
            skills['sensor.metric_%02d' % i] = {
                'targeted': True, 'reversibility': 'read_only', 'consent': 'none',
                'description': 'Inspect diagnostic telemetry channel %02d' % i,
                'input': {'properties': {'window_sec': {'type': 'integer'}, 'unit': {'type': 'string', 'enum': ['raw', 'si']}}},
            }
        return skills

    def test_select_top_k_skills_ranks_relevant_and_shrinks_prompt_over_70_percent(self):
        from src.runtime import nl_plan
        catalog = self._sample_catalog(80)
        devices = [{'label': 'Salon TV', 'category': 'tv'}, {'label': 'RoboVac', 'category': 'vacuum'}]

        top_tv = nl_plan.select_top_k_skills('baisse le son de la télé', catalog, k=10, devices=devices)
        self.assertEqual(len(top_tv), 10)
        self.assertIn('tv_volume_step', top_tv)

        top_vac = nl_plan.select_top_k_skills('lance le robot aspirateur', catalog, k=10, devices=devices)
        self.assertEqual(len(top_vac), 10)
        self.assertIn('vacuum.start', top_vac)

        full_prompt = nl_plan.build_prompt('baisse le son de la télé', devices, top_k=len(catalog), skills=catalog)
        filtered_prompt = nl_plan.build_prompt('baisse le son de la télé', devices, top_k=10, skills=catalog)
        reduction = 1.0 - (len(filtered_prompt) / len(full_prompt))
        self.assertGreater(reduction, 0.70)

    def test_local_chat_parses_native_tool_calls_and_preserves_json_fallback(self):
        from src.runtime import nl_plan
        seen_payloads = []

        def fake_tool_chat(payload):
            seen_payloads.append(payload)
            return {
                'model': 'qwen3:8b',
                'done': True,
                'done_reason': 'stop',
                'message': {
                    'role': 'assistant',
                    'content': '',
                    'tool_calls': [
                        {'function': {'name': 'tv_volume_step',
                                      'arguments': {'target': 'Salon TV', 'direction': 'down'}}},
                        {'function': {'name': 'vacuum.start',
                                      'arguments': json.dumps({'target': 'RoboVac', 'params': {}})}},
                    ],
                },
            }

        tools = nl_plan.build_ollama_tools({'tv_volume_step': self._sample_catalog(4)['tv_volume_step']})
        transport = nl_plan.local_chat('qwen3:8b', 'http://127.0.0.1:11434', chat=fake_tool_chat, tools=tools)
        res = transport('baisse le son et lance le robot')
        self.assertIn('tools', seen_payloads[0])
        self.assertEqual(len(res['tool_calls']), 2)
        parsed = json.loads(res['content'])
        self.assertEqual(parsed['outcome'], 'proposal')
        self.assertEqual(parsed['steps'], [
            {'skill_id': 'tv_volume_step', 'target': 'Salon TV', 'params': {'direction': 'down'}},
            {'skill_id': 'vacuum.start', 'target': 'RoboVac', 'params': {}},
        ])

        def fake_json_chat(payload):
            return {
                'model': 'qwen3:8b',
                'done': True,
                'done_reason': 'stop',
                'message': {'role': 'assistant', 'content': '{"steps": [{"skill_id": "vacuum.start", "target": "RoboVac", "params": {}}]}'},
            }

        json_res = nl_plan.local_chat('qwen3:8b', 'http://127.0.0.1:11434', chat=fake_json_chat)('lance')
        self.assertIn('"vacuum.start"', json_res['content'])
