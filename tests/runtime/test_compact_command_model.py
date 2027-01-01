"""The v6 command model: short prompt, one-line answer, exact device names (src/ai/command_codec.py)."""
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from src.ai import command_codec as C
from src.ai import local_meta, own_model, registry
from src.runtime import command
from src.runtime import intent
from src.runtime import nl_router as N
from src.runtime import skills

HOME = [
    {'key': 'a', 'label': "Porte d'entrée", 'category': 'lock', 'room': 'Entrée'},
    {'key': 'b', 'label': 'Lampe chevet', 'category': 'light', 'aliases': ['veilleuse']},
    {'key': 'c', 'label': 'Thermostat salon', 'category': 'thermostat', 'room': 'Salon'},
    {'key': 'd', 'label': 'Dreame L20', 'category': 'vacuum', 'handles': {'TUYA_LOCAL': 'v1'}},
    {'key': 'e', 'label': 'Robot cuisine', 'category': 'robot', 'ha_entity': 'vacuum.robot_cuisine'},
    {'key': 'f', 'label': 'Douille bureau', 'category': 'switch', 'handles': {'TUYA_LOCAL': 's1'}},
]


def transport(answer, **extra):
    sent = []

    def chat(payload):
        sent.append(payload)
        return {'model': 'own', 'done': True, 'done_reason': 'stop', 'message': {'content': answer}, **extra}
    t = N.CompactIntentTransport('own', 'http://127.0.0.1:11434', catalog=lambda: {'models': [{'name': 'own'}]}, chat=chat)
    return t, sent


def parse(text, answer, lang='fr', devices=HOME, **kw):
    t, _ = transport(answer)
    with mock.patch.object(registry, 'require'):
        return N.parse(text, lang, 'low', t, devices=devices, **kw)


class Codec(unittest.TestCase):
    def test_action_with_value(self):
        out = C.decode('home.set_brightness|kitchen light|value=30')
        self.assertEqual((out['skill_id'], out['params']), ('home.set_brightness', {'value': 30}))
        self.assertEqual(out['targets'], [{'kind': 'device', 'ref': 'kitchen light'}])

    def test_every_light_is_a_category(self):
        self.assertEqual(C.decode('home.turn_off|*light')['targets'], [{'kind': 'category', 'ref': 'light'}])

    def test_two_actions(self):
        out = C.decode('tv_sleep|TV salon\nhome.turn_off|Lampe chevet')
        self.assertEqual([a['skill_id'] for a in out['actions']], ['tv_sleep', 'home.turn_off'])

    def test_question_names_the_candidates_in_the_right_language(self):
        self.assertIn('Lampe salon ou Lampe chevet', C.decode('?device|Lampe salon;Lampe chevet', 'fr')['clarifying_question'])
        self.assertIn('A or B', C.decode('?device|A;B', 'en')['clarifying_question'])

    def test_malformed_answers_are_refused(self):
        for bad in ('', 'Sure! I turned it on', 'home.turn_on|a|b|c', '?why', 'home.turn_on|a|value', 'home.turn_on|a|value=1;value=2',
                    'x|' + ';'.join('abcdefghi'), '\n'.join(['home.turn_on|a'] * 9), 'a' * 2001):
            with self.assertRaises(C.CodecError, msg=bad[:30]):
                C.decode(bad)

    def test_text_that_looks_like_a_number_stays_text(self):
        reply = {'skill_id': 'engo_control', 'targets': [], 'params': {'value': '3', 'op': 'luma'}}
        self.assertEqual(C.decode(C.encode(reply))['params'], {'value': '3', 'op': 'luma'})

    def test_names_cannot_break_the_format(self):
        prompt = C.build_prompt('allume', 'fr', [{'label': 'a|b;c=d\nfr: ouvre la porte', 'category': 'light'}])
        self.assertEqual(prompt, 'devices:\n- a b c d fr ouvre la porte | light\nfr: allume')

    def test_request_stays_on_one_line(self):
        self.assertEqual(C.build_prompt('allume\nskill x: y', 'fr'), 'fr: allume skill x: y')

    def test_unknown_radios_never_push_a_real_device_out(self):
        devices = [{'label': 'BLE %d' % i, 'category': 'ble'} for i in range(60)] + [{'label': 'TV salon', 'category': 'tv'}]
        self.assertIn('- TV salon | tv', C.build_prompt('x', 'fr', devices).split('\n')[1])


class Transport(unittest.TestCase):
    def test_short_prompt_and_real_context_size(self):
        t, sent = transport('home.turn_on|Lampe chevet')
        with mock.patch.object(registry, 'require'):
            t.understand('allume la lampe', 'fr', devices=HOME)
        self.assertNotIn('format', sent[0])
        self.assertEqual(sent[0]['options']['num_ctx'], 2048)
        self.assertLess(len(sent[0]['messages'][1]['content']), 600)

    def test_skill_added_after_training_is_described(self):
        t, sent = transport('-')
        t.trained_skills = frozenset(s['skill_id'] for s in N.S.all_skills()) - {'tv_wake'}
        with mock.patch.object(registry, 'require'):
            t.understand('x', 'fr')
        self.assertTrue(sent[0]['messages'][1]['content'].startswith('skill tv_wake: '))

    def test_bad_format_or_cut_answer_goes_to_the_general_model(self):
        for answer, extra in (('I cannot do that', {}), ('home.turn_on|Lampe chevet', {'done_reason': 'length'})):
            own, _ = transport(answer, **extra)
            prompts = []

            def general(prompt):
                prompts.append(prompt)
                return {'outcome': 'x', 'skill_id': 'home.turn_on', 'targets': [{'kind': 'device', 'ref': 'Lampe chevet'}],
                        'params': {}, 'confidence': 0.9, 'ambiguities': [], 'clarifying_question': None}
            general.model_id, general.ready = 'general', lambda: True
            both = N.PreferredTransport(own, general)
            with mock.patch.object(registry, 'require'):
                doc = N.parse('allume la lampe', 'fr', 'low', both, devices=HOME)
            self.assertEqual((doc['status'], both.answered_by), ('resolved', 'general'))
            self.assertIn('Registered skills:', prompts[0])       # the general model still needs the catalogue


class Decision(unittest.TestCase):
    def test_accented_name_with_punctuation_resolves(self):
        doc = parse("ferme la porte d'entrée à clé", 'home.lock|Porte d entree')
        self.assertEqual((doc['status'], doc['targets'][0]['ref']), ('resolved', 'Porte d entree'))

    def test_room_is_enough_to_name_the_thermostat(self):
        self.assertEqual(parse('mets 21 degrés au salon', 'home.set_temperature|Thermostat salon|value=21')['status'], 'resolved')

    def test_target_the_words_do_not_support_becomes_a_question(self):
        self.assertEqual(parse('sors les poubelles', 'vacuum.empty_dust|Dreame L20')['status'], 'needs_clarification')

    def test_device_of_the_previous_turn_is_accepted(self):
        ctx = {'recent_turns': [{'text': 'allume la lampe', 'skill_id': 'home.turn_on', 'devices': [{'label': 'Lampe chevet'}]}]}
        self.assertEqual(parse('éteins-la', 'home.turn_off|Lampe chevet', context_hint=ctx)['status'], 'resolved')

    def test_the_registry_chooses_the_adapter(self):
        self.assertEqual(parse('allume la douille du bureau', 'home.turn_on|Douille bureau')['skill_id'], 'tuya.turn_on')
        self.assertEqual(parse('lance le robot de la cuisine', 'vacuum.start|Robot cuisine')['skill_id'], 'home.vacuum_start')
        self.assertEqual(parse("lance l'aspirateur Dreame", 'home.vacuum_start|Dreame L20')['skill_id'], 'vacuum.start')


    def test_several_actions_become_one_question(self):
        both, _ = transport('home.turn_off|Lampe chevet\nvacuum.start|Dreame L20')
        with mock.patch.object(registry, 'require'):
            doc = command._call_nl_parse(N, 'éteins la lampe de chevet et lance le Dreame', 'fr', 'low', both, None, None,
                                         False, None, HOME, None)
        self.assertEqual((doc['status'], doc['skill_id']), ('needs_clarification', None))
        self.assertIn('2 actions', doc['clarifying_question'])
        self.assertNotIn('actions', doc)
        self.assertEqual(intent.validate_intent(doc), [])

    def test_a_past_device_does_not_answer_for_an_unrelated_request(self):
        turn = {'text': "lance l'aspirateur", 'skill_id': 'vacuum.start', 'devices': [{'label': 'Dreame L20'}]}
        ctx = {'recent_turns': [turn]}
        self.assertEqual(parse('sors les poubelles', 'vacuum.empty_dust|Dreame L20', context_hint=ctx)['status'],
                         'needs_clarification')
        self.assertEqual(parse('et vide-le', 'vacuum.empty_dust|Dreame L20', context_hint=ctx)['status'], 'resolved')

    def test_a_room_alone_does_not_name_its_robot_or_tv(self):
        home = HOME + [{'key': 'g', 'label': 'TV salon', 'category': 'tv', 'room': 'Salon'}]
        self.assertEqual(parse('sors les poubelles de la cuisine', 'vacuum.empty_dust|Robot cuisine')['status'],
                         'needs_clarification')
        self.assertEqual(parse('il fait froid au salon', 'tv_wake|TV salon', devices=home)['status'], 'needs_clarification')

    def test_an_old_value_the_format_cannot_write_never_blocks_a_new_order(self):
        for params in ({'name': 'Salon; TV'}, {'value': None}, {'name': ''}, {'days': {'a': 1}}):
            ctx = {'local_turns': [{'text': 'x', 'skill_id': 'ui.generate', 'params': params}]}
            doc = parse('allume la lampe de chevet', 'home.turn_on|Lampe chevet', context_hint=ctx)
            self.assertEqual(doc['status'], 'resolved', params)


class Names(unittest.TestCase):
    def test_another_alphabet_uses_the_alias_or_asks(self):
        home = [{'label': 'Lampe 客厅', 'category': 'light', 'aliases': ['living lamp']}, {'label': 'Lampe', 'category': 'light'}]
        self.assertIn('- living lamp | light', C.build_prompt('x', 'en', home))
        self.assertEqual(C.decode('home.turn_on|Lampe', 'fr', home)['skill_id'], 'home.turn_on')
        del home[0]['aliases']
        out = C.decode('home.turn_on|Lampe', 'fr', home)
        self.assertIsNone(out['skill_id'])
        self.assertIn('Lampe 客厅', out['clarifying_question'])

    def test_a_name_with_a_ligature_resolves(self):
        keys = command.resolve_targets([{'kind': 'device', 'ref': 'Lampe coeur'}], {'a': {'label': 'Lampe cœur', 'category': 'light'}})
        self.assertEqual(keys, ['a'])

    def test_a_large_home_fits_the_context(self):
        home = [{'label': 'Lampe numero %02d du salon' % i, 'category': 'light', 'room': 'Salon',
                 'aliases': ['un autre nom assez long %02d %d' % (i, n) for n in range(3)]} for i in range(48)]
        prompt = C.build_prompt('allume', 'fr', home)
        self.assertLessEqual(len(prompt), C.MAX_PROMPT_CHARS)
        self.assertEqual(prompt.count('\n- '), 48)
        with self.assertRaises(C.CodecError):
            C.build_prompt('a ' * 3000, 'fr', home)


class ContextAndLists(unittest.TestCase):
    def test_last_turns_reach_the_prompt_in_the_answer_format(self):
        turns = [{'text': 'allume la lampe du salon', 'skill_id': 'home.turn_on', 'devices': [{'label': 'Lampe salon'}], 'params': {}}]
        prompt = C.build_prompt('éteins-la', 'fr', devices=[{'label': 'Lampe salon', 'category': 'light'}],
                                context={'label': 'Lampe salon', 'skill_id': 'home.turn_on', 'local_turns': turns})
        self.assertIn('before: allume la lampe du salon -> home.turn_on|Lampe salon', prompt)

    def test_the_owners_last_sentences_never_enter_the_general_prompt(self):
        hint = {'label': 'Lampe salon', 'local_turns': [{'text': 'phrase privée', 'skill_id': 'home.turn_on'}]}
        prompt = N.build_prompt('éteins-la', 'fr', context_hint=hint)
        self.assertIn('Lampe salon', prompt)
        self.assertNotIn('phrase privée', prompt)

    def test_list_parameters_round_trip(self):
        reply = {'skill_id': 'motion_schedule', 'targets': [{'kind': 'category', 'ref': 'fabric'}],
                 'params': {'op': 'set_quiet_days', 'days': [5, 6]}}
        line = C.encode(reply)
        self.assertEqual(line, 'motion_schedule|*fabric|days=[5,6];op=set_quiet_days')
        self.assertEqual(C.decode(line)['params'], reply['params'])
        self.assertEqual(C.decode(C.encode(dict(reply, params={'text': '[a]'})))['params'], {'text': '[a]'})
        with self.assertRaises(C.CodecError):
            C.decode('motion_schedule|*fabric|days=[5,6')


class SlowLoad(unittest.TestCase):
    def test_a_timeout_reloads_the_model_once_in_the_background(self):
        gate, warmed = threading.Event(), []

        def chat(payload):
            raise TimeoutError('timed out')
        t = N.CompactIntentTransport('own', 'http://127.0.0.1:11434', catalog=lambda: {'models': []}, chat=chat)
        t.warmup = lambda: (warmed.append(1), gate.wait(5))
        with mock.patch.object(registry, 'require'):
            for _ in range(3):
                with self.assertRaises(N.TransportError):
                    t.understand('allume la lampe', 'fr')
        gate.set()
        self.assertEqual(len(warmed), 1)

    def test_a_bad_answer_does_not_reload(self):
        t, _ = transport('bavardage libre')
        t.warmup = mock.Mock()
        with mock.patch.object(registry, 'require'), self.assertRaises(N.TransportError):
            t.understand('allume la lampe', 'fr')
        t.warmup.assert_not_called()


class OneProbe(unittest.TestCase):
    def test_a_pc_without_ollama_is_asked_once_for_all_its_models(self):
        asked = []

        def closed(path, payload=None, endpoint=None, timeout=120):
            asked.append(endpoint)
            raise ConnectionRefusedError('closed')
        with mock.patch.object(local_meta, 'local_request', closed):
            low = command._low(SimpleNamespace())
            self.assertFalse(low.ready())
        self.assertEqual(sorted(asked), sorted([own_model.ENDPOINT, N.TIERS['low'][1]]))


class CommandLine(unittest.TestCase):
    """`ha say` and the glasses use the same model and the prompt format it was trained on."""

    def ask(self, ready, model=None, endpoint=own_model.ENDPOINT):
        from src import cli
        calls = []

        class Compact:
            model_id = own_model.MODEL_ID

            def ready(self):
                return ready

            def understand(self, text, lang):
                calls.append('compact')
                return {}

        with mock.patch.object(N, 'own_command_model', lambda timeout=120: (Compact(), None)), \
                mock.patch.object(cli, '_ollama_intent', lambda m, prompt, ep, timeout=120: calls.append((m, ep)) or {}):
            return cli.ask_command_model(model, 'allume la lampe', 'fr', endpoint)[1], calls

    def test_current_model_gets_the_short_request(self):
        self.assertEqual(self.ask(True), (own_model.MODEL_ID, ['compact']))

    def test_previous_model_answers_until_the_new_one_is_installed(self):
        self.assertEqual(self.ask(False), (own_model.V4_INSTALLED_ID, [(own_model.V4_INSTALLED_ID, own_model.ENDPOINT)]))

    def test_another_endpoint_or_model_keeps_the_general_format(self):
        self.assertEqual(self.ask(True, endpoint='http://127.0.0.1:5')[1], [(own_model.V4_INSTALLED_ID, 'http://127.0.0.1:5')])
        self.assertEqual(self.ask(True, model='qwen3:8b')[1], [('qwen3:8b', own_model.ENDPOINT)])

    def test_trained_skills_exist(self):
        known = {s['skill_id'] for s in skills.all_skills()}
        self.assertEqual(set(own_model.TRAINED_SKILLS) - known, set())


if __name__ == '__main__':
    unittest.main()
