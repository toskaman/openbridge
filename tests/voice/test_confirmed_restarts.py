"""An unclear start is a reason to verify, never an executable order."""
import unittest

from tests.voice.companion_bench import fixture, replay
from tests.voice.test_room_free_confirmation import check


class ConfirmedStarts(unittest.TestCase):
    def test_require_two_complete_clean_readings_after_a_broken_start(self):
        for lang, named, plain, third, skill, target in (
            ('fr', "Allume l'alume la télé du salon.", 'Allume, eux, allume la télé du salon.',
             'Allume la télé du salon.', 'turn_on', 'tv'),
            ('fr', 'Allume, peut, allume la lampe du bureau.', 'Allume, eux, allume la lampe du bureau.',
             'Allume, eux, allume la lampe du bureau.', 'turn_on', 'bureau'),
            ('en', 'Switch off the living room TV. ' * 3, 'Switch off, um, switch off the living room TV.',
             'Switch off. Switch off the living room TV.', 'turn_off', 'tv'),
        ):
            with self.subTest(named=named):
                self.assertEqual(check(named, plain, third, lang=lang)['calls'], [('home.' + skill, target)])
                self.assertFalse(check(named, plain, third, lang=lang, server=fixture(False))['calls'])
                for bad in ('', named, plain + ' wait', 'non ' + third, third + ' demain', third + ' 2',
                            third + ' later', 'Éteins la télé du salon.', 'Switch on the living room TV.',
                            third.replace('salon', 'cuisine').replace('bureau', 'salon').replace('living room', 'office')):
                    self.assertFalse(check(named, plain, bad, lang=lang)['calls'], bad)
                    self.assertFalse(check(named, bad, third, lang=lang)['calls'], bad)
                for path in ('text', 'voice', 'wake'):
                    row = dict(path=path, lang=lang, transcript=named, expected='ignore')
                    self.assertFalse(replay(row)['calls'])

    def test_never_merge_distinct_orders_or_discard_a_partial_tail(self):
        one = 'Switch off the living room TV.'
        for broken in (one, 'Switch off the office TV.', 'Switch on the living room TV.',
                       'Switch off', 'Switch off the living room TV tomorrow.', 'Cancel.', 'No.'):
            named = one + ' ' + one + ' ' + broken
            if broken == one:
                named += ' Switch off the'
            self.assertFalse(check(named, one, one, lang='en')['calls'])
        for start in ('Allume un, allume', 'Allume 1, allume', 'Éteins peut, allume', 'Allume peut, éteins',
                      'Allume, non, allume', 'Allume le, allume', 'Attends, allume', 'Allume puis allume'):
            self.assertFalse(check(start + ' la télé du salon.', 'Allume la télé du salon.',
                                   'Allume la télé du salon.')['calls'])
        server = fixture()
        server.fabric_registry.devices['bureau']['aliases'].append('Peut')
        self.assertFalse(check('Allume peut allume la télé du salon.', 'Allume la télé du salon.',
                               'Allume la télé du salon.', server=server)['calls'])

    def test_only_confirm_whole_state_first_imperatives(self):
        for named, plain, skill, target in (
            ('Mais en route la lumière du bureau.', 'Mets en route la lumière du bureau.', 'turn_on', 'bureau'),
            ("Mais à l'arrêt la lampe du salon.", "Mets à l'arrêt la lampe du salon.", 'turn_off', 'salon'),
            ('Faudrez vous mettre en marche la lampe du salon.',
             'Vous pouvez vous mettre en marche la lampe du salon.', 'turn_on', 'salon'),
        ):
            with self.subTest(named=named):
                self.assertEqual(check(named, plain, plain)['calls'], [('home.' + skill, target)])
                self.assertFalse(check(named, plain, plain, server=fixture(False))['calls'])
                for bad in (named, '', 'Éteins la lumière du bureau', "Mets à l'arrêt la télé du salon.",
                            'Mets en route la lumière du salon.', plain + ' non', plain + ' dans cinq minutes',
                            plain + ' et la télé', plain + ' demain', plain + ' à 30 %'):
                    self.assertFalse(check(named, plain, bad)['calls'], bad)
                    self.assertFalse(check(named, bad, plain)['calls'], bad)
                for extra in (' attends', ' non', ' 2', ' si possible', ' et la télé', ' ou au salon'):
                    self.assertFalse(check(named + extra, plain, plain)['calls'])
                server = fixture()
                server.fabric_registry.devices['tv']['aliases'].append(named.split()[0])
                self.assertFalse(check(named, plain, plain, server=server)['calls'])
        for bad in ('Mais la lumière du bureau en route.', 'Mais en route la lumière du bureau non annule.',
                    'Mais en route la lumière du bureau dans une heure.', 'Mais en route la lumière du bureau 2.',
                    'Ne mets pas en route la lumière du bureau.', 'Mais en route la lumière du bureau et du salon.'):
            clean = 'Mets en route la lumière du bureau.'
            self.assertFalse(check(bad, clean, clean)['calls'])

    def test_missing_english_preposition_needs_two_exact_locations(self):
        named = 'Please turn the light on the office.'
        plain = 'Please turn the light on in the office.'
        self.assertEqual(check(named, plain, plain, lang='en')['calls'], [('home.turn_on', 'bureau')])
        self.assertFalse(check(named, plain, plain, lang='en', server=fixture(False))['calls'])
        for bad in ('Please turn the light on any office.', 'Please turn the light on in any office.',
                    'Please turn the light on in the living room.', 'Please turn the light off in the office.',
                    'Please turn the light on in the office later.', 'Please turn the light on in the office two.',
                    "Don't turn the light on in the office.", plain + ' wait', plain + ' and the TV', ''):
            for readings in ((named, bad, plain), (named, plain, bad), (bad, plain, plain)):
                with self.subTest(readings=readings):
                    self.assertFalse(check(*readings, lang='en')['calls'])
        server = fixture()
        server.fabric_registry.devices['tv']['aliases'].append('Light on the office')
        self.assertFalse(check(named, plain, plain, lang='en', server=server)['calls'])

    def test_alignment_is_limited_to_verification_audio(self):
        from src.ai.voice_signal import confirmation_audio
        import importlib.util
        if not importlib.util.find_spec('numpy'):
            self.skipTest('Optional Whisper backend requires NumPy')
        audio = bytes(31998) + b'\x11\x55'
        for model, lang, text in (
            ('base', 'fr', "Allume l'alume la télé du salon."),
            ('small', 'fr', "Allume, peut, allume la télé du salon."),
            ('base', 'en', 'Please turn the light on the office.'),
        ):
            with self.subTest(text=text):
                checked = confirmation_audio(audio, model, lang, text)
                self.assertLess(len(checked), len(audio))
                self.assertGreater(len(checked), .9 * len(audio))
                self.assertEqual(checked[-2:], audio[-2:])
                self.assertIs(confirmation_audio(audio, 'other', lang, text), audio)
                short = audio[:20]
                self.assertIs(confirmation_audio(short, model, lang, text), short)
        self.assertEqual(confirmation_audio(audio, 'base', 'fr', 'Mais en route la lampe du salon.'),
                         bytes(16000) + audio)

    def test_only_the_silent_final_s_can_differ_after_a_misheard_preposition(self):
        named = 'Mets dans route la lumière du bureau.'
        plain = 'Met en route la lumière du bureau.'
        third = 'Mets en route la lumière du bureau.'
        self.assertEqual(check(named, plain, third)['calls'], [('home.turn_on', 'bureau')])
        self.assertFalse(check(named, plain, third, server=fixture(False))['calls'])
        server = fixture()
        server.fabric_registry.devices['tv']['aliases'].append('Dans')
        self.assertFalse(check(named, plain, third, server=server)['calls'])
        for bad in (named, 'Mais en route la lumière du bureau.', 'Mets en route la lumière du salon.',
                    "Mets à l'arrêt la lumière du bureau.", plain + ' demain', 'Non ' + plain, plain + ' 2'):
            self.assertFalse(check(named, plain, bad)['calls'])
            self.assertFalse(check(named, bad, third)['calls'])

    def test_english_loop_needs_the_same_restarted_verb_in_both_checks(self):
        one = 'Switch off the living room TV.'
        loop = (one + ' ') * 3
        restart = 'Switch off, um, switch off the living room TV.'
        for bad in (one, 'Switch off, um, switch on the living room TV.',
                    'Switch off, um, switch off the living room TV. Cancel.',
                    'Switch off, um, switch off the office TV.', 'Switch off the living room TV on Monday.'):
            with self.subTest(bad=bad):
                self.assertFalse(check(loop, bad, restart, lang='en')['calls'])
                self.assertFalse(check(loop, restart, bad, lang='en')['calls'])

    def test_garbled_state_with_two_rooms_stops_before_fallback(self):
        text = 'Mais en haut la lampe du salon au sel du bureau.'
        self.assertEqual(check(text, text, '')['actual'], 'clarify')
        self.assertFalse(check(text, 'Mets en route la lampe du salon.',
                               'Mets en route la lampe du salon.')['calls'])
