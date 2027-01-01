"""Time, date and sums answered without a model; anything else is left to the order parser."""
import unittest
from datetime import datetime
from unittest import mock

from src.ai import oracle
from src.ai import quick_answers as Q

NOW = datetime(2027, 1, 1, 14, 5)


class Clock(unittest.TestCase):
    def test_time_and_date_in_both_languages(self):
        for text in ('Quelle heure est-il ?', 'quelle heure il est', 'Il est quelle heure ?', "Donne-moi l'heure",
                     "Peux-tu me dire l'heure s'il te plaît ?", 'Dis-moi quelle heure il est', 'quelle heure est-il maintenant'):
            self.assertEqual(Q.answer(text, NOW), 'Il est 14 h 05.', text)
        for text in ('What time is it?', "What's the time?", 'Can you tell me the time please?', 'tell me what time it is'):
            self.assertEqual(Q.answer(text, NOW), 'It is 14:05.', text)
        for text in ('Quel jour sommes-nous ?', 'On est quel jour ?', "Quelle est la date aujourd'hui ?", 'on est le combien'):
            self.assertEqual(Q.answer(text, NOW), 'Nous sommes vendredi 1er janvier 2027.', text)
        self.assertEqual(Q.answer('What day is it today?', NOW), 'It is Friday, 1 January 2027.')
        self.assertEqual(Q.clock('quel jour on est', datetime(2026, 8, 31)), 'Nous sommes lundi 31 août 2026.')

    def test_orders_places_and_other_questions_are_left_alone(self):
        for text in ('Quelle heure est-il à Tokyo ?', "Allume la lampe du salon à l'heure du repas", 'Allume la lampe du salon',
                     'Éteins la lumière du salon dans dix minutes', 'Quelle heure est-il et allume le salon',
                     'À quelle heure ferme le magasin ?', 'What time is it in Paris?', 'Quelle est la date de la bataille de Marignan ?',
                     "Quelle est la capitale de l'Italie ?", 'salon', 'oui', 'la', 'maintenant', '', None):
            self.assertIsNone(Q.answer(text, NOW), text)


class Sums(unittest.TestCase):
    def test_sums(self):
        for text, want in (('Combien font 12 fois 8 ?', '= 96'), ('combien fait 3 plus 4', '= 7'), ('12 x 8', '= 96'),
                           ('calcule 10 ÷ 4', '= 2.5'), ('What is 7 times 6?', '= 42'), ('combien font 2,5 + 1', '= 3.5'),
                           ('100 divisé par 8', '= 12.5'), ('combien fait 9 moins 12', '= -3')):
            self.assertEqual(Q.answer(text), want, text)

    def test_not_a_sum(self):
        for text in ('allume 2 lampes', 'mets la lampe 2 plus fort', 'volume plus', 'salon 20', '5 / 0', 'combien font 12',
                     'allume la lampe 1 plus 2', '06 12 34 56 78', '2027-01-01 12:30'):
            self.assertIsNone(Q.answer(text), text)


class PlainFailure(unittest.TestCase):
    def test_internal_reasons_become_a_readable_sentence(self):
        for why in ('all local tiers failed', 'no registered skill matches',
                    'no local command model is running on this PC; connect one in Settings, or use the buttons'):
            self.assertIn('pas reconnu', Q.plain_failure(why, 'fr'))
            self.assertIn('did not recognise', Q.plain_failure(why, 'en'))
        self.assertLessEqual(len(Q.plain_failure('all local tiers failed', 'fr')), 150)
        self.assertEqual(Q.plain_failure('Lumière Salon: fait, vérifié', 'fr'), 'Lumière Salon: fait, vérifié')


class OracleClock(unittest.TestCase):
    def test_oracle_reads_the_pc_clock_without_any_network_call(self):
        with mock.patch.object(oracle, '_call_gemini_grounded', side_effect=AssertionError('network')), \
                mock.patch.object(Q, 'datetime', mock.Mock(now=lambda: NOW)):
            self.assertEqual(oracle.oracle_answer('Quelle heure est-il ?')['answer'], 'Il est 14 h 05.')
        with mock.patch.object(Q, 'datetime', mock.Mock(now=lambda: NOW.replace(minute=6))):    # never cached
            res = oracle.oracle_answer('Quelle heure est-il ?')
        self.assertEqual((res['answer'], res['source']), ('Il est 14 h 06.', 'clock'))


if __name__ == '__main__':
    unittest.main()
