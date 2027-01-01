"""Everyday settings by rule: the whole sentence is explained, or nothing happens. No model anywhere."""
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from src.ai import setting_orders as SO
from src.runtime import command
from src.runtime import device_names as DN
from src.runtime import nl_router as NR
from src.runtime.intent import validate_intent

HOME = {
    'tv': {'key': 'tv', 'label': 'Android TV', 'category': 'tv', 'handles': {'ADB': 1}},
    'hall': {'key': 'hall', 'label': 'Lumière Couloir', 'category': 'switch', 'handles': {'TUYA_LOCAL': 1}},
    'room': {'key': 'room', 'label': 'Lumière Salon', 'category': 'switch', 'handles': {'TUYA_LOCAL': 1}},
}
RICH = {
    'lamp': {'label': 'Lampe de chevet', 'category': 'light', 'room': 'chambre', 'ha_entity': 'light.a'},
    'ceiling': {'label': 'Plafonnier cuisine', 'category': 'light', 'ha_entity': 'light.b'},
    'heat': {'label': 'Nest', 'category': 'thermostat', 'room': 'salon', 'ha_entity': 'climate.a'},
    'bose': {'label': 'Bose', 'category': 'media_player', 'room': 'salon', 'ha_entity': 'media_player.a'},
    'robot': {'label': 'Roborock', 'category': 'vacuum', 'handles': {'TUYA_LOCAL': 1}},
}


class NoModel:
    """No Ollama on this PC: every check of it is counted."""
    model_id, endpoint = 'none', 'http://127.0.0.1:1'

    def __init__(self):
        self.checks = 0

    def ready(self):
        self.checks += 1
        return False

    def __call__(self, prompt):
        raise NR.TransportError('no model')


def server(devices):
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices=devices), command_low=NoModel(),
                           command_medium=NoModel(), command_cloud_enabled=False)


def ask(text, lang='fr', devices=HOME, srv=None):
    with mock.patch.object(command, '_provider', return_value=None):
        return command.parse_request(srv or server(devices), {'text': text, 'lang': lang})['intent']


class Numbers(unittest.TestCase):
    def test_spoken_numbers(self):
        for words, want in (('vingt', '20'), ('vingt et un', '21'), ('soixante et onze', '71'), ('dix sept', '17'),
                            ('soixante dix sept', '77'), ('quatre vingt', '80'), ('quatre vingt dix neuf', '99'),
                            ('quatre vingt un', '81'), ('twenty one', '21'), ('one hundred', '100'), ('un peu', 'un peu')):
            with self.subTest(words=words):
                self.assertEqual(SO.digits(words), want)


class Settings(unittest.TestCase):
    def test_orders_of_a_small_home_without_any_model(self):
        for text, lang, skill, params, refs in (
                ('mets la télé à 14', 'fr', 'tv_volume_set', {'value': 14}, ['tv']),
                ('mets le volume à vingt', 'fr', 'tv_volume_set', {'value': 20}, ['tv']),
                ('monte le son', 'fr', 'tv_volume_step', {'direction': 'up'}, ['tv']),
                ('baisse un peu le son de la télé', 'fr', 'tv_volume_step', {'direction': 'down'}, ['tv']),
                ('turn the volume up', 'en', 'tv_volume_step', {'direction': 'up'}, ['tv']),
                ('coupe le son', 'fr', 'tv_volume_set', {'value': 0}, ['tv']),
                ('lance Netflix sur la télé', 'fr', 'app_launch', {'package': 'com.netflix.ninja'}, ['tv']),
                ('éteins toutes les lumières', 'fr', 'tuya.turn_off', {}, ['hall', 'room']),
                ('turn the living room light off', 'en', 'tuya.turn_off', {}, ['room'])):
            with self.subTest(text=text):
                doc = ask(text, lang)
                self.assertEqual((doc['status'], doc['skill_id'], doc['params'], [t['ref'] for t in doc['targets']]),
                                 ('resolved', skill, params, refs))
                self.assertEqual(doc['provenance']['parser'], 'rules')
                self.assertEqual(validate_intent(doc), [])

    def test_levels_of_a_rich_home(self):
        for text, lang, skill, params, ref in (
                ('tamise la lampe de chevet à 30 %', 'fr', 'home.set_brightness', {'value': 30}, 'lamp'),
                ('mets la lumière de la cuisine à la moitié', 'fr', 'home.set_brightness', {'value': 50}, 'ceiling'),
                ('set the kitchen light to 40 percent', 'en', 'home.set_brightness', {'value': 40}, 'ceiling'),
                ('mets le chauffage à 19,5 degrés', 'fr', 'home.set_temperature', {'value': 19.5}, 'heat'),
                ('heating on nineteen please', 'en', 'home.set_temperature', {'value': 19}, 'heat'),
                ('mets le Bose en muet', 'fr', 'home.media_mute', {'value': 1}, 'bose'),
                ('coupe la musique', 'fr', 'home.media_pause', {}, 'bose'),
                ('chanson suivante', 'fr', 'home.media_next', {}, 'bose'),
                ('mets le plafonnier en bleu', 'fr', 'home.set_color', {'value': 240}, 'ceiling'),
                ("renvoie l'aspirateur à sa base", 'fr', 'vacuum.dock', {}, 'robot')):
            with self.subTest(text=text):
                doc = ask(text, lang, RICH)
                self.assertEqual((doc['status'], doc['skill_id'], doc['params'], [t['ref'] for t in doc['targets']]),
                                 ('resolved', skill, params, [ref]))

    def test_what_is_not_a_setting_never_acts(self):
        for text, lang in (('mets la télé à 20 heures', 'fr'), ('ne monte pas le son', 'fr'),
                           ('baisse le son dans dix minutes', 'fr'), ('éteins le salon et monte le son', 'fr'),
                           ('tu as monté le son hier', 'fr'), ('pourquoi le son est à 20', 'fr'),
                           ('mets la télé à 300', 'fr'), ('mets 20', 'fr'), ('baisse la télé de 20', 'fr'),
                           ('mets la télé de la cave à 20', 'fr'), ('turn the volume up if it rains', 'en'),
                           ('allume la télé à 20', 'fr'), ('set the tv to 7:30', 'en')):
            with self.subTest(text=text):
                self.assertNotEqual(ask(text, lang)['status'], 'resolved')

    def test_an_on_off_switch_says_it_has_no_level(self):
        doc = ask('mets la lumière du salon à 30 %')
        self.assertEqual(doc['status'], 'unsupported')
        self.assertIn('sans réglage de luminosité', doc['ambiguities'][0])

    def test_two_devices_become_a_question_with_their_names(self):
        two = dict(HOME, other={'key': 'other', 'label': 'Télé chambre', 'category': 'tv', 'handles': {'ADB': 1}})
        doc = ask('monte le son', devices=two)
        self.assertEqual(doc['status'], 'needs_clarification')
        self.assertIn('Télé chambre', doc['clarifying_question'])
        self.assertEqual([t['ref'] for t in ask('monte le son de la télé de la chambre', devices=two)['targets']], ['other'])

    def test_a_childs_room_is_not_the_bedroom(self):
        devices = {'a': {'label': 'Lampe chambre', 'category': 'light', 'ha_entity': 'light.a'},
                   'b': {'label': 'Lampe chambre enfants', 'category': 'light', 'ha_entity': 'light.b'}}
        doc = ask('mets la lampe de la chambre à 20 %', devices=devices)
        self.assertEqual([t['ref'] for t in doc['targets']], ['a'])


class NoWait(unittest.TestCase):
    def test_a_missing_model_is_checked_in_the_background_only(self):
        srv = server(HOME)
        first = ask('il fait trop sombre dans le salon', srv=srv)
        self.assertEqual(first['status'], 'escalation_required')
        self.assertIn("Je n'ai pas compris", first['ambiguities'][0])
        seen = srv.command_low.checks
        ask('il fait trop sombre dans la cuisine', srv=srv)
        self.assertEqual(srv.command_low.checks, seen)          # no second wait
        srv.command_local_down_until = time.monotonic() - 1     # the minute is over
        gate = command.threading.Event()
        srv.command_low.ready = lambda: gate.wait(5)            # slow check: the order must not wait for it
        start = time.monotonic()
        ask('il fait trop sombre dans le couloir', srv=srv)
        self.assertLess(time.monotonic() - start, 2)
        gate.set()
        for _ in range(100):
            if srv.command_local_down_until == 0.0:
                break
            time.sleep(0.02)
        self.assertEqual(srv.command_local_down_until, 0.0)     # the model is back


class FromThePhone(unittest.TestCase):
    """A Companion runs a sound order by itself; the owner's per-device voice switch still decides for speech."""

    def run_it(self, text, voice=True, typed=False):
        devices = {k: dict(v, voice_orders=voice) for k, v in HOME.items()}
        srv = server(devices)
        doc = ask(text, srv=srv)
        with mock.patch.object(command, 'approve', return_value={}), \
                mock.patch.object(command, 'execute', return_value={'state': 'EXECUTED'}) as ran:
            return DN.run_if_allowed(srv, doc, 'fr', allow_without_voice_flag=typed), ran.called

    def test_sound_orders_run(self):
        for text in ('monte le son', 'mets la télé à 14', 'mets le son de la télé à 20 pour cent'):
            with self.subTest(text=text):
                out, ran = self.run_it(text)
                self.assertTrue(ran, out)
        self.assertTrue(self.run_it('monte le son', voice=False, typed=True)[1])

    def test_speech_needs_the_owners_switch(self):
        self.assertEqual(self.run_it('monte le son', voice=False), (None, False))

    def test_a_forged_order_does_not_run(self):
        srv = server({k: dict(v, voice_orders=True) for k, v in HOME.items()})
        doc = dict(ask('mets la télé à 14', srv=srv), params={'value': 90})
        with mock.patch.object(command, 'execute') as ran:
            DN.run_if_allowed(srv, doc, 'fr')
        self.assertFalse(ran.called)


if __name__ == '__main__':
    unittest.main()
