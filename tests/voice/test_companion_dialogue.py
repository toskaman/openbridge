"""SIMULATED dialogues through the companion command drain."""
import unittest
from unittest.mock import patch

from src.runtime import command, command_drain
from tests.voice.companion_bench import fixture, replay
from tests.voice.test_companion_phrasing import say


def send(server, relay_id, text, path='voice'):
    return replay(dict(transcript=text, lang='fr', path=path, expected='ignore'),
                  server=server, relay_id=relay_id)


class DialogueTests(unittest.TestCase):
    def test_room_from_another_relay_cannot_complete_a_choice(self):
        for path in ('text', 'voice', 'wake'):
            with self.subTest(path=path):
                server = fixture()
                a, b = 'r' * 59 + '1', 'r' * 59 + '2'
                self.assertEqual(send(server, a, 'éteins la lumière', 'wake')['actual'], 'clarify')
                self.assertFalse(send(server, b, 'salon', path)['calls'])
                self.assertEqual(send(server, a, 'bureau')['calls'], [('home.turn_off', 'bureau')])

    def test_cancel_only_affects_the_speaking_relay(self):
        server = fixture()
        send(server, 'phone', 'allume la lampe')
        send(server, 'watch', 'non annule')
        self.assertEqual(send(server, 'phone', 'bureau')['calls'], [('home.turn_on', 'bureau')])

    def test_approval_and_execution_stay_in_the_relay_session(self):
        server = fixture()
        sessions = []

        def parse(server, body):
            sessions.append(body['session_id'])
            return command.parse_request(server, body)

        with patch.object(command, 'approve', return_value={}) as approve, \
                patch.object(command, 'execute', return_value={'state': 'EXECUTED'}) as execute, \
                patch.object(command, '_low', return_value=None):
            for relay_id in ('phone', 'watch'):
                cmd = dict(kind='wake', lang='fr', text='allume la lampe du salon', session_id='default')
                command_drain._handle(server, {}, relay_id, cmd, parse, None, None, None)
                self.assertNotEqual(sessions[-1], 'default')
                self.assertEqual(approve.call_args.kwargs['session_id'], sessions[-1])
                self.assertEqual(execute.call_args.kwargs['session_id'], sessions[-1])
        self.assertNotEqual(*sessions)

    def test_execution_error_is_never_retried_with_a_different_signature(self):
        cmd = dict(kind='wake', lang='fr', text='allume la lampe du salon')
        with patch.object(command, 'approve', return_value={}), \
                patch.object(command, 'execute', side_effect=TypeError('callback failure')) as execute, \
                patch.object(command, '_low', return_value=None):
            with self.assertRaisesRegex(TypeError, 'callback failure'):
                command_drain._handle(fixture(), {}, 'phone', cmd, None, None, None, None)
            execute.assert_called_once()

    def test_pending_lamp_cannot_replace_a_different_or_missing_device(self):
        for reply in ('allume la télé du bureau', 'allume le ventilateur du salon',
                      'allume la lampe du salon 2', 'allume le four du bureau',
                      'éteins la lampe du salon et la télévision'):
            with self.subTest(reply=reply):
                server = fixture()
                self.assertEqual(say('éteins la lampe', server=server)['actual'], 'clarify')
                self.assertFalse(say(reply, server=server)['calls'])

    def test_new_verbs_do_not_inherit_pending_confidence(self):
        for phrase in ('allume la lumière du salonn', 'allume la lampe de salon stop',
                       'je pense allumer celle du salon', 'arrête puis allume la lampe du salon'):
            for path in ('voice', 'wake', 'text'):
                with self.subTest(path=path, phrase=phrase):
                    server = fixture()
                    say('allume la lampe', server=server)
                    self.assertFalse(say(phrase, path=path, server=server)['calls'])

    def test_voice_refusal_retires_the_choice(self):
        for path in ('wake', 'voice'):
            server = fixture()
            say('éteins la lampe', server=server)
            self.assertEqual(say('redémarre la télé', path=path, server=server)['actual'], 'refuse')
            self.assertFalse(say('bureau', path=path, server=server)['calls'])

    def test_oracle_question_cannot_leave_an_action_armed(self):
        from src.ai import oracle
        for kind in ('voice', 'oracle'):
            server = fixture()
            send(server, 'phone', 'éteins la lampe')
            cmd = dict(kind=kind, lang='fr', text='salon', mode='oracle', bytes=2, sha256='0'*64, clip_id='vabc12')
            with patch.object(oracle, 'oracle_answer', return_value={'answer': 'OK', 'latency_ms': 1}), \
                    patch.object(oracle, 'push_oracle_to_hud'), \
                    patch.object(command, 'parse_request', side_effect=AssertionError('unexpected parsing')):
                command_drain._handle(server, dict(url='fake', key=b''), 'phone', cmd, None,
                                      lambda *a, **k: bytes(2), lambda *a: 'salon', None)
            self.assertFalse(send(server, 'phone', 'salon')['calls'])

    def test_colloquial_cancellations_retire_the_choice(self):
        for phrase in ('laisse tomber', 'annuler', 'oublie ça', 'tant pis', 'never mind', 'nevermind', 'forget it'):
            with self.subTest(phrase=phrase):
                server = fixture()
                say('éteins la lumière', server=server)
                self.assertFalse(say(phrase, server=server)['calls'])
                self.assertFalse(say('salon', server=server)['calls'])


class SpokenRequests(unittest.TestCase):
    def test_requests_on_behalf_of_the_speaker(self):
        for phrase, lang, target, skill in (
            ('Allume-moi la lumière du bureau', 'fr', 'bureau', 'turn_on'),
            ('Éteins-moi la télé du salon, merci', 'fr', 'tv', 'turn_off'),
            ('Tu peux m’ouvrir les volets du salon ?', 'fr', 'blinds', 'cover_open'),
            ('Pourriez-vous m’éteindre la lampe du salon ?', 'fr', 'salon', 'turn_off'),
            ('S’il te plaît, est-ce que tu peux m’allumer la lampe du bureau ?', 'fr', 'bureau', 'turn_on'),
            ('Tu peux me fermer les volets du salon ?', 'fr', 'blinds', 'cover_close'),
            ('Can you turn the office lamp on for me?', 'en', 'bureau', 'turn_on'),
            ('Switch off the living room TV for me please', 'en', 'tv', 'turn_off'),
            ('Please open the living room blinds for me', 'en', 'blinds', 'cover_open'),
        ):
            for path in ('text', 'voice', 'wake'):
                with self.subTest(path=path, phrase=phrase):
                    self.assertEqual(say(phrase, lang, path)['calls'], [('home.' + skill, target)])

    def test_request_must_still_be_direct_and_complete(self):
        for phrase, lang in (
            ('Elle vient de m’allumer la lampe du bureau', 'fr'),
            ('Dis-moi si tu peux m’allumer la lampe du bureau', 'fr'),
            ('Peux-tu me dire si la lampe du salon est allumée ?', 'fr'),
            ('N’allume-moi surtout pas la lumière du salon', 'fr'),
            ('Ouvre-moi le portail du salon', 'fr'),
            ('Ferme-moi les volets du salon à 30 %', 'fr'),
            ('Éteins-moi la lampe du salon, ou plutôt celle du bureau', 'fr'),
            ('Allume-moi la lampe du salon 2', 'fr'),
            ('Tu peux m’ouvrir les volets du salon demain ?', 'fr'),
            ('Did you turn the office lamp on for me?', 'en'),
            ('Turn off the office lamp for me and the TV', 'en'),
            ('Please open the front door for me', 'en'),
            ('Could you turn the office lamp on for me in 5 minutes?', 'en'),
            ('Don’t switch the living room TV off for me', 'en'),
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase, lang)['calls'])

    def test_no_new_permission_for_polite_phrases(self):
        for path in ('voice', 'wake'):
            self.assertFalse(say('Allume-moi la lampe du salon', 'fr', path, fixture(False))['calls'])
            self.assertFalse(say('Turn the office lamp on for me', 'en', path, fixture(False))['calls'])
