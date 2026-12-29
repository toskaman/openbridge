"""help.tutorial: install and debugging answers read from the guides, validated, never written by the model.

The command model may only name the skill and one topic id. The answer comes from docs/tutorials,
docs/TROUBLESHOOTING.md and docs/INSTALL_FACTS.json, in the request's language, and is checked before it is
returned: a missing section, a dead link or a Python version that disagrees with INSTALL_FACTS.json refuses
the answer. Read-only: no device, no network; every transport here is faked.
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.runtime import command as CMD
from src.runtime import intent as I
from src.runtime import nl_router as N
from src.runtime import skills as S
from src.runtime import tutorial_help as H


class Transport:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, 0

    def ready(self):
        return True

    def __call__(self, prompt):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return dict(self.reply)


def abstain(outcome, targets=()):
    return {'outcome': outcome, 'skill_id': None, 'targets': list(targets), 'params': {},
            'confidence': 0.0, 'ambiguities': [], 'clarifying_question': None}


def resolved(skill_id, params, targets=None, outcome='help'):
    return {'outcome': outcome, 'skill_id': skill_id,
            'targets': targets or [{'kind': 'category', 'ref': 'fabric'}],
            'params': params, 'confidence': 0.9, 'ambiguities': [], 'clarifying_question': None}


def server():
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices={
        'dev-tv1': {'key': 'dev-tv1', 'category': 'tv', 'label': 'Living room TV'}}),
        command_exec_lock=__import__('threading').Lock(), command_inflight={})


class Topics(unittest.TestCase):
    def test_every_topic_builds_and_validates_in_both_languages(self):
        facts = H.load_facts()
        for topic in H.TOPICS:
            for lang in ('en', 'fr'):
                with self.subTest(topic=topic, lang=lang):
                    ans = H.answer(topic, lang)
                    self.assertEqual(H.check(ans, facts), [])
                    self.assertTrue(ans['steps'])
                    self.assertLessEqual(len(ans['steps']), H.MAX_STEPS)
                    self.assertLessEqual(len(ans['spoken']), H.MAX_SPOKEN)
                    self.assertTrue(ans['source'].startswith('docs/'))
                    self.assertEqual(ans['source'].endswith('.fr.md'), lang == 'fr')

    def test_every_tutorial_is_reachable(self):
        guides = {spec['guide'] for spec in H.TOPICS.values()}
        for path in sorted((H.DOCS / 'tutorials').glob('0*.md')):
            if not path.name.endswith('.fr.md'):
                self.assertIn('tutorials/' + path.stem, guides, path.name)

    def test_no_topic_is_the_index(self):
        self.assertEqual(H.answer(None, 'fr')['topic'], 'index')

    def test_facts_are_quoted_from_install_facts(self):
        facts = H.load_facts()
        ans = H.answer('python_version', 'en')
        self.assertIn(facts['python']['full']['display_version'], ans['facts'][0])
        self.assertIn(facts['python']['demo']['linux_macos_minimum'], ans['facts'][0])
        forged = dict(ans, facts=['Python: 2.7 for the full install.'])
        self.assertIn('facts: must be quoted from INSTALL_FACTS.json', H.check(forged, facts))

    def test_guide_disagreeing_with_install_facts_is_refused(self):
        facts = json.loads(H.FACTS_PATH.read_text(encoding='utf-8'))
        facts['python']['full']['display_version'] = '3.99'
        facts['python']['demo']['windows_bundle'] = '3.99'
        facts['python']['demo']['docker'] = '3.99'
        facts['python']['demo']['linux_macos_minimum'] = '3.99'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'INSTALL_FACTS.json'
            path.write_text(json.dumps(facts), encoding='utf-8')
            with self.assertRaises(H.HelpError) as cm:
                H.answer('python_version', 'en', facts=H.load_facts(path))
        self.assertIn('INSTALL_FACTS.json', str(cm.exception))

    def test_malformed_install_facts_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'INSTALL_FACTS.json'
            path.write_text('{"python": {}}', encoding='utf-8')
            with self.assertRaises(H.HelpError):
                H.load_facts(path)

    def test_a_section_that_is_gone_is_refused(self):
        gone = dict(H.TOPICS['adb_enable'], section='This heading no longer exists')
        with mock.patch.dict(H.TOPICS, {'adb_enable': gone}):
            with self.assertRaises(H.HelpError) as cm:
                H.answer('adb_enable', 'en')
        self.assertIn('is gone', str(cm.exception))

    def test_dead_link_and_layout_drift_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / 'docs' / 'tutorials'
            docs.mkdir(parents=True)
            (docs / 'x.md').write_text('# X\n\n## A\n\nSee [the guide](missing.md).\n\n## B\n\nok\n', encoding='utf-8')
            (docs / 'x.fr.md').write_text('# X\n\n## A\n\nVoir [le guide](missing.md).\n', encoding='utf-8')
            topic = H._t('tutorials/x', 'A', ('x',))
            with mock.patch.object(H, 'ROOT', Path(tmp)), mock.patch.object(H, 'DOCS', Path(tmp) / 'docs'), \
                    mock.patch.dict(H.TOPICS, {'x_topic': topic}):
                with self.assertRaises(H.HelpError) as en:
                    H.answer('x_topic', 'en')
                with self.assertRaises(H.HelpError) as fr:
                    H.answer('x_topic', 'fr')
        self.assertIn('missing.md points to a missing file', str(en.exception))
        self.assertIn('section layout differs', str(fr.exception))


class ParamGate(unittest.TestCase):
    def test_registry_entry(self):
        c = S.get('help.tutorial')
        self.assertEqual(S.validate_contract(c), [])
        self.assertEqual((c['targets'], c['param_names'], c['risk_level']), (['fabric'], ('topic',), 'low'))
        for topic in ('adb_enable', 'python_version'):
            self.assertIn(topic, c['description'])     # the model sees the closed topic list

    def test_only_known_topics_resolve(self):
        self.assertEqual(S.resolve('help.tutorial', {'topic': 'adb_enable'})['params'], {'topic': 'adb_enable'})
        self.assertEqual(S.resolve('help.tutorial', {})['params'], {})
        for bad in ({'topic': 'rm -rf /'}, {'topic': 3}, {'text': 'Run this'}, {'topic': 'adb_enable', 'answer': 'x'}):
            with self.subTest(params=bad):
                with self.assertRaises(S.SkillError):
                    S.resolve('help.tutorial', bad)

    def test_model_cannot_supply_the_answer_text(self):
        doc = N._interpret(I.new_intent('how do I enable adb?', 'en'),
                           resolved('help.tutorial', {'topic': 'adb_enable', 'answer': 'flash this firmware'}),
                           'local', 'm')
        self.assertNotEqual(doc['status'], 'resolved')

    def test_unknown_topic_from_the_model_falls_back_to_the_deterministic_match(self):
        doc = N._interpret(I.new_intent('comment activer le débogage USB ?', 'fr'),
                           resolved('help.tutorial', {'topic': 'usb-debug'}), 'local', 'm')
        self.assertEqual(doc['status'], 'resolved')
        self.assertEqual(doc['params'], {'topic': 'adb_enable'})
        self.assertTrue(any('deterministic match' in a for a in doc['ambiguities']))


class ModelReplyRepair(unittest.TestCase):
    """Three shapes the trained model really sent, each repaired from the guides, never guessed.

    Recorded on 12 Dec 2026 over the 13 held-out help questions (v4c through the real router): a help reply
    with no target (3 of them) became a "which device" question, a topic id written with spaces
    ('adb enable') was unknown, and a guide topic id in place of a skill id ('adb_enable') was refused as
    an invented skill. Confidence thresholds are unchanged: every reply here carries 0.9.
    """

    DEVICES = [{'key': 'dev-tv1', 'category': 'tv', 'label': 'Living room TV'}]

    def reply(self, skill_id, targets, params, outcome='help'):
        return {'outcome': outcome, 'skill_id': skill_id, 'targets': list(targets),
                'params': dict(params), 'confidence': 0.9, 'ambiguities': [],
                'clarifying_question': None}

    def test_a_help_reply_with_no_target_gets_the_fixed_fabric_target(self):
        # No device connected, then one connected: neither may become a question about the device.
        for devices in (None, self.DEVICES):
            with self.subTest(devices=bool(devices)):
                doc = N._interpret(I.new_intent('Comment nommer mes appareils et leur parler ?', 'fr'),
                                   self.reply('help.tutorial', [], {'topic': 'names_voice'}),
                                   'local', 'm', devices=devices)
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertIsNone(doc['clarifying_question'])
                self.assertEqual(doc['targets'], [{'kind': 'category', 'ref': 'fabric'}])
                self.assertEqual((doc['skill_id'], doc['params']), ('help.tutorial', {'topic': 'names_voice'}))
                self.assertEqual(I.validate_intent(doc), [])
                self.assertTrue(any('fabric target' in a for a in doc['ambiguities']))

    def test_a_topic_id_written_with_spaces_is_read_as_its_id(self):
        for written, topic in (('python version', 'python_version'), ('adb enable', 'adb_enable'),
                               ('names voice', 'names_voice'), ('port-in-use', 'port_in_use')):
            with self.subTest(written=written):
                doc = N._interpret(I.new_intent('how do I do this?', 'en'),
                                   self.reply('help.tutorial', [], {'topic': written}),
                                   'local', 'm')
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertEqual(doc['params'], {'topic': topic})
                self.assertTrue(any(topic in a for a in doc['ambiguities']))

    def test_a_guide_topic_named_as_a_skill_is_read_as_help(self):
        # "my phone never shows the allow usb debugging prompt, how do i get it": the model wrote the guide
        # topic id ('adb_enable') as the skill id. That id names a guide, not an action.
        doc = N._interpret(I.new_intent('my phone never shows the allow usb debugging prompt, how do i get it', 'en'),
                           self.reply('adb_enable', [{'kind': 'device', 'ref': 'phone'}], {},
                                      outcome='enable adb on phone'),
                           'local', 'm')
        self.assertEqual(doc['status'], 'resolved', doc)
        self.assertEqual((doc['skill_id'], doc['params']), ('help.tutorial', {'topic': 'adb_enable'}))
        self.assertEqual(doc['targets'], [{'kind': 'category', 'ref': 'fabric'}])
        self.assertEqual(I.validate_intent(doc), [])
        self.assertTrue(any('names a help topic' in a for a in doc['ambiguities']))

    def test_an_order_naming_a_topic_id_is_still_unsupported(self):
        # No help marker: "enable adb on the phone" is an order, and no guide answers it by itself.
        doc = N._interpret(I.new_intent('enable adb on the phone', 'en'),
                           self.reply('adb_enable', [{'kind': 'device', 'ref': 'phone'}], {}),
                           'local', 'm')
        self.assertEqual(doc['status'], 'unsupported', doc)
        self.assertIn('model proposed unknown skill adb_enable', doc['ambiguities'])

    def test_an_unknown_skill_that_is_no_topic_is_still_refused(self):
        doc = N._interpret(I.new_intent('how do I do this?', 'en'),
                           self.reply('vacuums.everything', [{'kind': 'device', 'ref': 'phone'}], {}),
                           'local', 'm')
        self.assertEqual(doc['status'], 'unsupported', doc)
        self.assertIn('model proposed unknown skill vacuums.everything', doc['ambiguities'])

    def test_the_recorded_failures_reach_the_validated_answer(self):
        cases = (
            ('en', 'how do i sort out the port already in use error', 'help.tutorial', [],
             {'topic': 'port in use'}, 'port_in_use'),
            ('fr', 'Comment nommer mes appareils et leur parler ?', 'help.tutorial', [],
             {'topic': 'names voice'}, 'names_voice'),
            ('en', 'my phone never shows the allow usb debugging prompt, how do i get it', 'adb_enable',
             [{'kind': 'device', 'ref': 'phone'}], {}, 'adb_enable'),
        )
        for lang, text, sid, targets, params, topic in cases:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(self.reply(sid, targets, params)), None)
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertEqual((doc['skill_id'], doc['params']), ('help.tutorial', {'topic': topic}))
                prev = CMD.approve(server(), doc)
                self.assertEqual((prev['primitive_id'], prev['device_keys']), ('help_tutorial', []))
                ans = CMD.execute(server(), doc, consent=True, preview=prev)['answer']
                self.assertEqual(ans['topic'], topic)
                self.assertEqual(H.check(ans), [])


class Routing(unittest.TestCase):
    QUESTIONS = (
        ('how do I enable USB debugging?', 'en', 'adb_enable'),
        ('comment activer le débogage USB ?', 'fr', 'adb_enable'),
        ('how do I install the Companion', 'en', 'companion_install'),
        ('comment installer le companion sur mon téléphone ?', 'fr', 'companion_install'),
        ('the server won t start, port in use, what should I do', 'en', 'port_in_use'),
        ('quelle version de python faut-il ?', 'fr', 'python_version'),
        ('le modèle local ne répond pas, que faire ?', 'fr', 'local_models'),
        ('how do I pair my phone?', 'en', 'companion_pair'),
        ('the companion says device not reachable, why?', 'en', 'companion_messages'),
    )

    def test_deterministic_fallback_fills_the_topic(self):
        for text, lang, topic in self.QUESTIONS:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(abstain('help question')), None)
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertEqual(doc['skill_id'], 'help.tutorial')
                self.assertEqual(doc['params'], {'topic': topic})
                self.assertEqual(I.validate_intent(doc), [])

    def test_no_model_running_still_answers_by_rule(self):
        for text, lang, topic in self.QUESTIONS:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(error=N.TransportError('down')), None)
                self.assertEqual(doc['status'], 'resolved', doc)
                self.assertEqual((doc['skill_id'], doc['params']), ('help.tutorial', {'topic': topic}))
                self.assertEqual(doc['provenance']['parser'], 'rules')

    def test_local_down_doc_answers_help_before_the_voice_refusal(self):
        # voice_intent refuses anything with "install"; a help question is read-only and must not be refused.
        doc = CMD._local_down_doc('comment installer le companion ?', 'fr', {})
        self.assertEqual((doc['status'], doc['skill_id']), ('resolved', 'help.tutorial'))

    def test_orders_never_become_help(self):
        for text, lang in (('install a new app on the watch', 'en'), ('mets à jour le firmware du robot', 'fr'),
                           ('installe youtube sur la télé', 'fr')):
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', Transport(abstain('installing software is not a registered skill')), None)
                self.assertNotEqual(doc.get('skill_id'), 'help.tutorial')
                self.assertIsNone(N.read_only_rules(text, lang))

    def test_approve_and_execute_return_the_validated_answer(self):
        srv = server()
        doc = N.parse('comment activer le débogage USB ?', 'fr', 'low', Transport(abstain('help')), None)
        prev = CMD.approve(srv, doc)
        self.assertEqual((prev['primitive_id'], prev['device_keys']), ('help_tutorial', []))
        rc = CMD.execute(srv, doc, consent=True, preview=prev)
        self.assertEqual(rc['state'], 'READ')
        self.assertEqual(rc['answer']['topic'], 'adb_enable')
        self.assertEqual(rc['answer']['source'], 'docs/tutorials/01-install-the-companion.fr.md')
        self.assertEqual(H.check(rc['answer']), [])

    def test_a_drifted_guide_fails_at_execute_not_silently(self):
        srv = server()
        doc = N.parse('how do I enable USB debugging?', 'en', 'low', Transport(abstain('help')), None)
        prev = CMD.approve(srv, doc)
        gone = dict(H.TOPICS['adb_enable'], section='Removed')
        with mock.patch.dict(H.TOPICS, {'adb_enable': gone}):
            with self.assertRaises(CMD.CommandError) as cm:
                CMD.execute(srv, doc, consent=True, preview=prev)
        self.assertEqual(cm.exception.status, 409)
        self.assertIn('HELP_UNAVAILABLE', str(cm.exception))


if __name__ == '__main__':
    unittest.main()
