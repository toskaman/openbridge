"""Levels are not times, and the repaired order reaches the command model. SIMULATED, no device, no model."""
import unittest
from unittest.mock import patch

from src.ai import voice_normalize as VN, voice_orders
from src.runtime import command_drain
from tests.voice.companion_bench import fixture
from tests.voice.test_companion_phrasing import say


def drain(text, kind='voice', lang='fr', server=None):
    """(status, report, texts given to the parser) for one order."""
    seen = []

    def parse(server, body):
        seen.append(body['text'])
        return {'intent': {'status': 'unsupported', 'ambiguities': ['none']}}

    cmd = dict(kind=kind, lang=lang, text=text, clip_id='vabc12', bytes=2, sha256='0' * 64)
    with patch('socket.socket', side_effect=AssertionError('network forbidden')):
        status, report = command_drain._handle(
            server or fixture(), dict(url='simulated', key=b'', aead=True), 'fixture', cmd, parse,
            lambda *a, **k: bytes(2), lambda pcm, lang: text, None)
    return status, report, seen


class LevelsAndTimes(unittest.TestCase):
    def test_a_later_moment_is_never_run_now(self):
        for text in ('mets le chauffage à 20 quand je rentre', 'mets le chauffage à 20 lundi',
                     "mets le chauffage à 20 dès que j'arrive", 'mets le chauffage à 21 vers 18',
                     'monte le son à 20 quand le film commence', 'allume la lampe pendant 10 minutes',
                     'turn off the lamp when I leave', 'turn on the lamp on Monday'):
            self.assertTrue(voice_orders.needs_single_order(text), text)

    def test_a_level_is_not_a_time(self):
        for text, lang in (
                ('mets le volume à 20', 'fr'), ('Mets le volume à 5.', 'fr'), ('monte le son à 35', 'fr'),
                ('mets le volume de la télé à 20', 'fr'), ("mets le volume à 20 s'il te plaît", 'fr'),
                ('mets le chauffage à 21 degrés', 'fr'), ('mets le chauffage à 21°C', 'fr'),
                ('mets le chauffage à 21,5 degrés', 'fr'), ('mets le chauffage à 21 degrés dans le salon', 'fr'),
                ('baisse le chauffage à 19', 'fr'), ('mets le chauffage à vingt et un degrés', 'fr'),
                ('mets le volume à vingt et un', 'fr'), ('set the thermostat at 21', 'en'),
                ('raise the heating at 21 degrees', 'en'), ('mets la prise sans fil en marche', 'fr'),
                ('allume la prise sans fil', 'fr'), ('éteins le casque sans-fil', 'fr')):
            with self.subTest(text=text):
                self.assertIsNone(voice_orders.screen(text, lang))

    def test_a_delayed_order_still_stops(self):
        orders = {'fr': ('mets le volume à 20', 'mets le chauffage à 21 degrés', 'allume la lampe du salon',
                         'mets le chauffage à vingt et un degrés'),
                  'en': ('raise the volume at 20', 'turn on the living room lamp', 'raise the heating at 21 degrees')}
        delays = {'fr': ('à 20h', 'à 20 h', 'à 20h30', 'à 20 heures', 'à 20:30', 'à vingt heures', 'à vingt et une heures',
                         'dans dix minutes', 'dans vingt-cinq minutes', 'dans vingt et une minutes', 'ce soir', 'demain',
                         'à midi', 'à 8'),
                  'en': ('at 8 pm', 'at 8 p.m.', 'at eight pm', 'at 20:30', 'at 8', 'in ten minutes',
                         'in twenty five minutes', 'tonight', 'at noon')}
        for lang, rows in orders.items():
            for order in rows:
                for delay in delays[lang]:
                    for text in (f'{order} {delay}', f'{delay} {order}'):
                        with self.subTest(text=text):
                            self.assertEqual((voice_orders.screen(text, lang) or ['ran'])[0], 'needs_clarification')

    def test_a_time_without_a_level_still_stops(self):
        for text in ('mets le volume à 20h', 'mets le volume à 20 heures', 'mets le volume à 20 30',
                     'mets le chauffage à 8', 'mets le chauffage en marche à 20', 'mets la lampe à 20',
                     'mets la télé à 20', 'allume le chauffage à 20', 'mets son réveil à 20',
                     'vers 20h mets le volume à 15', 'mets le volume à 20 du soir', 'éteins le chauffage à 21 degrés'):
            with self.subTest(text=text):
                self.assertEqual((voice_orders.screen(text, 'fr') or ['ran'])[0], 'needs_clarification')

    def test_two_orders_still_stop(self):
        for text in ('mets le volume à 20 et allume la lampe', 'mets le volume à vingt et allume la lampe',
                     'mets le volume à vingt et une lampe', 'mets le volume à vingt et un peu plus fort',
                     'mets le chauffage à 21 degrés puis ferme les volets', 'mets le volume à 20 et à 30'):
            with self.subTest(text=text):
                self.assertEqual((voice_orders.screen(text, 'fr') or ['ran'])[0], 'needs_clarification')

    def test_without_is_still_a_refusal(self):
        for text in ('sans allumer la lampe', 'allume la lampe sans la télé', "n'allume pas la prise sans fil"):
            with self.subTest(text=text):
                self.assertEqual(voice_orders.screen(text, 'fr')[0], 'unsupported')

    def test_percent_and_dim_keep_asking(self):
        for text, lang in (('mets la lampe à 50%', 'fr'), ('mets le volume à 50 pour cent', 'fr'),
                           ('dim the lights', 'en')):
            with self.subTest(text=text):
                self.assertEqual(voice_orders.screen(text, lang)[0], 'needs_clarification')


class OrderRepairs(unittest.TestCase):
    def test_single_reading(self):
        for heard, want, lang in (
                ('Mets la lampe à 50%.', 'Mets la lampe à 50 pour cent.', 'fr'),
                ('Set the lamp to 50% now', 'Set the lamp to 50 percent now', 'en'),
                ('mets le chauffage à 21°C', 'mets le chauffage à 21 degrés', 'fr'),
                ('mets le chauffage à 21 °.', 'mets le chauffage à 21 degrés.', 'fr'),
                ('mets la lampe à cinquante pour cent', 'mets la lampe à 50 pour cent', 'fr'),
                ('mets la lampe à cinquante pour sang', 'mets la lampe à 50 pour cent', 'fr'),
                ('mets la lampe à 50 pour sang', 'mets la lampe à 50 pour cent', 'fr'),
                ('mets le volume à quatre-vingt-dix-sept', 'mets le volume à 97', 'fr'),
                ('mets le chauffage à vingt et un degrés', 'mets le chauffage à 21 degrés', 'fr'),
                ('set the volume to twenty-five', 'set the volume to 25', 'en'),
                ('Étant la lumière du salon', 'Éteins la lumière du salon', 'fr'),
                ('Et teint la lumière', 'Éteins la lumière', 'fr'),
                ('Mais la télé en marche', 'Mets la télé en marche', 'fr'),
                ('mes la télé sur Netflix', 'mets la télé sur Netflix', 'fr'),
                ('Ferme les volés du salon', 'Ferme les volets du salon', 'fr'),
                ('Lance la spirateur', "Lance l'aspirateur", 'fr'),
                ('Close the blines', 'Close the blinds', 'en')):
            with self.subTest(heard=heard):
                text, repairs = VN.repair_order(heard, lang)
                self.assertEqual(text, want)
                self.assertTrue(repairs)
                self.assertEqual(VN.repair_order(text, lang), (text, []))

    def test_left_alone(self):
        for text, lang in (
                ('Allume la lampe du salon', 'fr'), ('Éteins la télé', 'fr'), ('turn off the light', 'en'),
                ('mets le son de telle façon', 'fr'), ('mais la télé est allumée', 'fr'), ('mes volets sont fermés', 'fr'),
                ('mais non', 'fr'), ("en étant là", 'fr'), ('allume la lampe un', 'fr'), ('allume la lampe deux', 'fr'),
                ('mets le volume à vingt heures', 'fr'), ('mets le volume à vingt trente', 'fr'),
                ('mets le volume à cent vingt', 'fr'), ('mets le volume à un niveau normal', 'fr'),
                ('mets le volume à sans pour cent', 'fr'), ('tu les voles', 'fr'), ('set the volume to fifteen hundred', 'en'),
                ('turn of the light', 'en'), ('du sang pour sang', 'fr')):
            with self.subTest(text=text):
                self.assertEqual(VN.repair_order(text, lang), (text, []))

    def test_numbers_keep_their_value(self):
        self.assertEqual({n for n in VN._NUMBER_WORDS.values()}, set(range(101)))
        for words, value in (('soixante et onze', 71), ('soixante dix', 70), ('quatre vingts', 80), ('quatre vingt un', 81),
                             ('quatre vingt onze', 91), ('dix sept', 17), ('cent', 100), ('ninety nine', 99),
                             ('fifty', 50), ('fifteen', 15), ('trente et un', 31)):
            with self.subTest(words=words):
                self.assertEqual(VN.repair_order(f'volume to {words} percent', 'en')[0], f'volume to {value} percent')

    def test_a_device_name_is_never_repaired(self):
        self.assertEqual(VN.repair_order('ferme les volés', 'fr', ['Les Volés']), ('ferme les volés', []))

    def test_telle_as_a_french_word(self):
        for text in ('regle le de telle facon', 'mets le sur telle page'):
            self.assertEqual(VN.repair(text), (text, []))
        for text in ('via la telle', 'un scan sur telle'):
            self.assertEqual(VN.repair(text)[1], ['telle->tele'])


class DrainPassesTheRepair(unittest.TestCase):
    def test_model_reads_the_repair_and_the_report_keeps_what_was_heard(self):
        for kind in ('voice', 'wake'):
            status, report, seen = drain('Mets le chauffage à vingt et un degrés', kind)
            self.assertEqual(seen, ['Mets le chauffage à 21 degrés'])
            if kind == 'voice':
                self.assertIn('Heard: "Mets le chauffage à vingt et un degrés"', report)

    def test_typed_text_is_taken_as_written(self):
        self.assertEqual(drain('lance la spirateur', 'text')[2], ['lance la spirateur'])

    def test_a_repair_cannot_get_past_a_check(self):
        for text in ('mets la lampe à 50 pour sang', 'étant la lumière du salon', "mais la lampe du salon à l'arrêt",
                     'ferme les volés du salon ce soir', "n'ouvre pas les volés"):
            with self.subTest(text=text):
                self.assertEqual(drain(text)[2], [])

    def test_a_repaired_name_runs_and_a_repaired_verb_asks(self):
        self.assertEqual(say('Ferme les volés du salon')['calls'], [('home.cover_close', 'blinds')])
        server = fixture()
        for text in ('Et teint la lampe du salon', 'Mes la télé du salon en marche'):
            with self.subTest(text=text):
                result = say(text, server=server)
                self.assertEqual((result['actual'], result['calls']), ('clarify', []))
                self.assertFalse(say('oui', server=server)['calls'])


if __name__ == '__main__':
    unittest.main()
