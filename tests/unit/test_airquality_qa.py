# SPDX-License-Identifier: AGPL-3.0-only
"""What the owner can ask about the air, and what the answer must say.

Every sentence below is a real question shape: varied word order, missing accents, synonyms, French and English.
The answers are checked to give a plain judgement (bon / moyen / mauvais) and an action, never a measurement.
"""
import re
import unittest
from pathlib import Path

from src import airquality_qa
from src.airquality_phrases import PHRASES


GOOD = {'pm02': 120.0, 'rco2': 700.0}
PM_MEDIUM = {'pm02': 320.0, 'rco2': 700.0}
CO2_MEDIUM = {'pm02': 120.0, 'rco2': 1100.0}
PM_BAD = {'pm02': 700.0, 'rco2': 800.0}
CO2_BAD = {'pm02': 120.0, 'rco2': 1650.0}
DANGER = {'pm02': 120.0, 'rco2': 1900.0}
BOTH_BAD = {'pm02': 700.0, 'rco2': 1650.0}



def bench_module():
    """The live bench, loaded from scripts/ so its rules can be checked without a server."""
    import importlib.util
    path = Path(__file__).resolve().parents[2] / 'scripts' / 'verify' / 'airquality_ask_bench.py'
    spec = importlib.util.spec_from_file_location('airquality_ask_bench', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SharedCorpus(unittest.TestCase):
    """The bench and this test read one list, so the two corpora cannot diverge unseen."""

    def test_the_bench_asks_the_same_list(self):
        self.assertIs(bench_module().PHRASES, PHRASES)

    def test_corpus_is_unique_and_bilingual(self):
        texts = [q for q, _, _ in PHRASES]
        self.assertEqual(len(texts), len(set(texts)), 'a question appears twice')
        self.assertEqual({lang for _, _, lang in PHRASES}, {'fr', 'en'})
        self.assertGreaterEqual(len(PHRASES), 60)


class BenchRules(unittest.TestCase):
    """The four live-bench rules, checked here so a broken rule fails without a sensor."""

    def setUp(self):
        self.problems = bench_module().problems
        self.good = {'intent': 'status', 'lang': 'fr', 'quality': 'bad',
                     'text': "L'air est mauvais. Ouvrez les fenêtres."}

    def test_a_valid_answer_has_no_problem(self):
        self.assertEqual(self.problems(self.good, 'fr', 'status'), [])

    def test_every_rule_is_named(self):
        self.assertEqual(self.problems({**self.good, 'text': 'Le CO2 atteint 1600 ppm.'}, 'fr', 'status'), ['NUMBER'])
        self.assertEqual(self.problems(self.good, 'en', 'status'), ['LANGUAGE'])
        self.assertEqual(self.problems(self.good, 'fr', 'pm'), ['INTENT'])
        self.assertEqual(self.problems({**self.good, 'quality': 'unknown'}, 'fr', 'status'), ['NO READING'])

    def test_a_threshold_answer_may_state_numbers(self):
        answer = {'intent': 'threshold', 'lang': 'fr', 'quality': 'good',
                  'text': 'Les seuils sont 500, 1500 et 1800.'}
        self.assertEqual(self.problems(answer, 'fr', 'threshold'), [])

    def test_a_gas_safety_answer_needs_no_reading(self):
        answer = {'intent': 'gas', 'lang': 'fr', 'quality': 'unknown',
                  'text': 'Sortez. Appelez les secours : 18 ou 112.'}
        self.assertEqual(self.problems(answer, 'fr', 'gas'), [])


def digits_outside_co2(text):
    return re.search(r'\d', text.replace('CO2', ''))


class Understanding(unittest.TestCase):
    def test_every_phrase_gets_the_right_intent_and_language(self):
        for text, intent, lang in PHRASES:
            with self.subTest(text=text):
                got_intent, got_lang = airquality_qa.classify(text)
                self.assertEqual(got_intent, intent)
                self.assertEqual(got_lang, lang)

    def test_empty_question_is_unclear(self):
        self.assertEqual(airquality_qa.classify('   ')[0], 'unclear')
        self.assertEqual(airquality_qa.classify(None)[0], 'unclear')

    def test_language_hint_only_breaks_a_tie(self):
        self.assertEqual(airquality_qa.detect_lang("Quelle est la qualité de l'air ?", 'en'), 'fr')
        self.assertEqual(airquality_qa.detect_lang('How is the air?', 'fr'), 'en')

    def test_a_polite_suffix_does_not_hide_the_question(self):
        # "when is CO2 dangerous, thanks" is a question, not a thank you.
        for text in ('when is CO2 dangerous thanks', 'quelle limite pour les particules merci',
                     'please, what are the thresholds thanks'):
            with self.subTest(text=text):
                self.assertNotIn(airquality_qa.classify(text)[0], ('greeting', 'thanks'))
        self.assertEqual(airquality_qa.classify('when is CO2 dangerous thanks'), ('threshold', 'en'))
        self.assertEqual(airquality_qa.classify('à partir de combien le CO2 est dangereux'),
                         ('threshold', 'fr'))

    def test_a_greeting_or_thanks_alone_still_works(self):
        self.assertEqual(airquality_qa.classify('Bonjour')[0], 'greeting')
        self.assertEqual(airquality_qa.classify('hello, thanks')[0], 'greeting')
        self.assertEqual(airquality_qa.classify('merci beaucoup')[0], 'thanks')
        self.assertEqual(airquality_qa.classify("bonjour, quelle est la qualité de l'air")[0], 'status')

    def test_a_product_question_never_gets_an_air_all_clear(self):
        for text in ('il faut un filtre', 'je veux un purificateur', 'la climatisation est allumée',
                     'il faut un déshumidificateur'):
            with self.subTest(text=text):
                self.assertEqual(airquality_qa.classify(text)[0], 'unclear')
                out = airquality_qa.answer(text, GOOD, lang='fr', online=True)
                self.assertNotIn("L'air est bon", out['text'])

    def test_damp_and_cramped_rooms_are_stuffy(self):
        for text in ("ça sent l'humidité", 'la chambre est moite', 'on se sent à l’étroit'):
            with self.subTest(text=text):
                self.assertEqual(airquality_qa.classify(text)[0], 'stuffy')

    def test_advice_questions_are_actions_and_cigarette_smoke_is_particles(self):
        self.assertEqual(airquality_qa.classify("qu'est-ce que je fais pour l'air")[0], 'action')
        self.assertEqual(airquality_qa.classify('la pièce sent la cigarette merci')[0], 'pm')
        self.assertEqual(airquality_qa.classify('quand est-ce que la voix prévient')[0], 'threshold')

    def test_where_the_reading_comes_from_is_a_device_question(self):
        for text in ('Where does the reading come from?', "D'où vient la lecture ?",
                     'where is the sensor data from?'):
            with self.subTest(text=text):
                self.assertEqual(airquality_qa.classify(text)[0], 'device')


class Answers(unittest.TestCase):
    def ask(self, text, metrics=None, **kw):
        return airquality_qa.answer(text, GOOD if metrics is None else metrics, **kw)

    def test_quality_is_bon_moyen_mauvais_danger(self):
        cases = [(GOOD, 'good'), (PM_MEDIUM, 'medium'), (CO2_MEDIUM, 'medium'),
                 (PM_BAD, 'bad'), (CO2_BAD, 'bad'), (DANGER, 'danger'), (BOTH_BAD, 'bad')]
        for metrics, quality in cases:
            with self.subTest(metrics=metrics):
                self.assertEqual(airquality_qa.assess(metrics)['quality'], quality)

    def test_status_answer_says_the_level_and_what_to_do(self):
        cases = [
            (GOOD, 'fr', "L'air est bon"),
            (PM_MEDIUM, 'fr', "L'air est moyen"),
            (PM_BAD, 'fr', "L'air est mauvais"),
            (DANGER, 'fr', "L'air est mauvais"),
            (GOOD, 'en', 'The air is good'),
            (CO2_MEDIUM, 'en', 'The air is medium'),
            (PM_BAD, 'en', 'The air is bad'),
        ]
        for metrics, lang, lead in cases:
            with self.subTest(metrics=metrics, lang=lang):
                out = self.ask('How is the air?' if lang == 'en' else "Quelle est la qualité de l'air ?", metrics)
                self.assertTrue(out['text'].startswith(lead))
                self.assertEqual(out['lang'], lang)

    def test_answers_have_no_numbers(self):
        # Every intent except an explicit question about the thresholds must avoid measurements.
        for text, intent, _ in PHRASES:
            if intent in ('threshold', 'gas'):
                continue
            for metrics in (GOOD, PM_MEDIUM, CO2_MEDIUM, PM_BAD, CO2_BAD, DANGER, BOTH_BAD):
                with self.subTest(text=text, metrics=metrics):
                    out = self.ask(text, metrics)
                    self.assertIsNone(digits_outside_co2(out['text']), out['text'])
                    self.assertIsNone(digits_outside_co2(out['say']), out['say'])
        # A partial reading must stay number-free too.
        for metrics in ({'rco2': 700.0}, {'pm02': 120.0}):
            for text, intent, _ in PHRASES:
                if intent in ('threshold', 'gas'):
                    continue
                with self.subTest(text=text, metrics=metrics):
                    out = self.ask(text, metrics)
                    self.assertIsNone(digits_outside_co2(out['text']), out['text'])

    def test_no_reading_at_all_is_not_an_old_reading(self):
        out = self.ask("Quelle est la qualité de l'air ?", {}, online=False)
        self.assertEqual(out['quality'], 'unknown')
        self.assertIn("Je ne vois pas le capteur", out['text'])
        self.assertNotIn('ancienne', out['text'])

    def test_threshold_question_states_the_thresholds(self):
        out = self.ask('Quels sont les seuils ?')
        self.assertEqual(out['intent'], 'threshold')
        for number in ('500', '1500', '1800'):
            self.assertIn(number, out['text'])
        out = self.ask('What are the limits?')
        self.assertEqual(out['intent'], 'threshold')
        self.assertIn('500', out['text'])

    def test_particles_question_answers_yes_or_no(self):
        self.assertIn('Oui, il y a des particules', self.ask('Y a-t-il des particules ?', PM_BAD)['text'])
        self.assertIn('Non, je ne vois pas de particules', self.ask('Y a-t-il des particules ?', GOOD)['text'])
        self.assertIn('Yes, there are fine particles', self.ask('Are there particles?', PM_BAD)['text'])
        self.assertIn('No, I do not see fine particles', self.ask('Are there particles?', GOOD)['text'])

    def test_familiar_stuffy_phrases_are_understood(self):
        cases = [("ça sent le renfermé", 'stuffy', 'fr'), ("on étouffe ici", 'stuffy', 'fr'),
                 ("is the room stuffy?", 'stuffy', 'en'), ("il y a de la fumée de cigarette", 'pm', 'fr')]
        for text, intent, lang in cases:
            with self.subTest(text=text):
                self.assertEqual(airquality_qa.classify(text), (intent, lang))

    def test_familiar_air_complaints_are_stuffy(self):
        cases = [("l'air est confiné", 'fr'), ("ça manque d'air", 'fr'),
                 ('does it smell damp?', 'en'), ('the room needs air', 'en'),
                 ('does it smell of damp', 'en'), ('damp smell', 'en'), ('does it smell wet?', 'en'),
                 ('the room needs fresh air', 'en'), ("la pièce a besoin d'air", 'fr')]
        for text, lang in cases:
            with self.subTest(text=text):
                out = self.ask(text, GOOD)
                self.assertEqual(out['intent'], 'stuffy')
                self.assertEqual(out['lang'], lang)
                self.assertIn('ne mesure pas les odeurs' if lang == 'fr' else 'do not measure smells', out['text'])
        out = self.ask('the room needs air', DANGER)
        self.assertIn('right now', out['text'])
        out = self.ask("ça manque d'air", DANGER)
        self.assertIn('tout de suite', out['text'])
        out = self.ask('does it smell damp?', CO2_BAD)
        self.assertIn('too much CO2', out['text'])
        self.assertIn('Open the windows', out['text'])
        # A room complaint still gets the airing advice when the sensor is away, without inventing a level.
        out = self.ask('the room needs air', GOOD, online=False)
        self.assertIn('cannot see the sensor', out['text'])
        self.assertIn('air it', out['text'])
        self.assertNotIn('The air is good', out['text'])
        out = self.ask("l'air est confiné", GOOD, stale=True)
        self.assertIn('ancienne', out['text'])
        self.assertIn('aérez', out['text'])
        # Products are not room complaints, and they never get an air all-clear.
        for text in ('the room needs air conditioning', 'the room needs an air purifier', 'the room needs an air filter'):
            with self.subTest(text=text):
                out = self.ask(text, GOOD)
                self.assertEqual(out['intent'], 'unclear')
                self.assertNotIn('The air is good', out['text'])

    def test_stuffy_answer_says_what_is_measured_and_what_to_do(self):
        out = self.ask('ça sent le renfermé', GOOD)
        self.assertIn('ne mesure pas les odeurs', out['text'])
        self.assertIn('aérez', out['text'])
        self.assertIsNone(digits_outside_co2(out['text']))
        out = self.ask('on étouffe ici', DANGER)
        self.assertIn('tout de suite', out['text'])
        self.assertIn('sortez', out['text'])
        out = self.ask('is the room stuffy?', CO2_BAD)
        self.assertIn('too much CO2', out['text'])
        self.assertIn('Open the windows', out['text'])
        out = self.ask('the room smells musty', GOOD)
        self.assertIn('do not measure smells', out['text'])
        self.assertIn('air it', out['text'])
        out = self.ask('is the room stuffy?', GOOD, online=False)
        self.assertIn('cannot see the sensor', out['text'])

    def test_gas_smell_gets_a_safety_answer_not_a_reading(self):
        cases = [("ça sent le gaz", 'fr'), ("il y a une odeur de gaz", 'fr'), ("fuite de gaz", 'fr'),
                 ("il y a du gaz dans la cuisine", 'fr'), ("I smell gas", 'en'), ("there is a gas leak", 'en'),
                 ("there is a gas odour", 'en'), ("the gas alarm is beeping", 'en')]
        for text, lang in cases:
            with self.subTest(text=text):
                out = self.ask(text, GOOD)
                self.assertEqual(out['intent'], 'gas')
                self.assertEqual(out['lang'], lang)
                self.assertEqual(out['quality'], 'unknown')
                self.assertIn('112', out['text'])
                self.assertIn('Sortez' if lang == 'fr' else 'Leave the room', out['text'])
                self.assertIn('ne mesure pas le gaz' if lang == 'fr' else 'does not measure gas', out['text'])
                for forbidden in ('particules', 'ppm', 'µg', 'CO2'):
                    self.assertNotIn(forbidden, out['text'])
        # A gas safety question never gets an air all-clear, and a device question stays a device question.
        for text in ('Should I worry about gas?', 'Is gas dangerous?', 'Should I turn off the gas?'):
            with self.subTest(text=text):
                out = self.ask(text, GOOD)
                self.assertEqual(out['intent'], 'gas')
                self.assertIn('Leave the room', out['text'])
        self.assertEqual(airquality_qa.classify('Which gas sensor do you use?'), ('device', 'en'))
        # The same instruction must come with no reading at all.
        out = self.ask("ça sent le gaz", GOOD, online=False)
        self.assertEqual(out['intent'], 'gas')
        self.assertIn('Sortez', out['text'])

    def test_cigarette_smoke_gets_the_particle_answer(self):
        out = self.ask('il y a de la fumée de cigarette', PM_BAD)
        self.assertEqual(out['intent'], 'pm')
        self.assertIn('particules fines', out['text'])
        out = self.ask('is there cigarette smoke?', PM_BAD)
        self.assertEqual(out['intent'], 'pm')
        self.assertIn('fine particles', out['text'])
        # No particle sensor: the statement still gets the airing advice, never a silent dead end.
        out = self.ask('il y a de la fumée de cigarette', {'rco2': 700.0})
        self.assertEqual(out['intent'], 'pm')
        self.assertIn('ne vois pas la mesure des particules', out['text'])
        self.assertIn('aérez quand même', out['text'])

    def test_off_topic_words_do_not_become_air_answers(self):
        for text in ('Où acheter des cigarettes ?', 'Le sac est lourd', 'The bread is stale'):
            with self.subTest(text=text):
                self.assertEqual(airquality_qa.classify(text)[0], 'unclear')

    def test_particles_question_at_medium_does_not_overstate(self):
        out = self.ask('Y a-t-il des particules ?', PM_MEDIUM)
        self.assertIn('un peu de particules', out['text'])
        self.assertNotIn('sans doute', out['text'])

    def test_co2_question_answers_yes_or_no(self):
        self.assertIn('beaucoup trop', self.ask('Y a-t-il trop de CO2 ?', DANGER)['text'])
        self.assertIn('trop de CO2', self.ask('Y a-t-il trop de CO2 ?', CO2_BAD)['text'])
        self.assertIn('reste bas', self.ask('Y a-t-il trop de CO2 ?', GOOD)['text'])
        self.assertIn('far too much', self.ask('Is there too much CO2?', DANGER)['text'])

    def test_action_question_matches_the_state(self):
        self.assertIn('Ouvrez tout de suite', self.ask('Faut-il aérer ?', DANGER)['text'])
        self.assertIn('Ouvrez les fenêtres', self.ask('Faut-il aérer ?', PM_BAD)['text'])
        self.assertIn('Aérez quelques minutes', self.ask('Faut-il aérer ?', CO2_MEDIUM)['text'])
        self.assertIn("Rien à faire", self.ask('Faut-il aérer ?', GOOD)['text'])

    def test_why_question_names_the_cause_without_a_number(self):
        out = self.ask("Pourquoi l'air est mauvais ?", BOTH_BAD)
        self.assertIn('particules', out['text'])
        self.assertIn('CO2', out['text'])
        self.assertIsNone(digits_outside_co2(out['text']))

    def test_health_answer_is_prudent_at_danger(self):
        out = self.ask('Mon bébé peut rester ?', DANGER)
        self.assertIn('pas bon pour une personne fragile', out['text'])
        self.assertIn('avis médical', out['text'])

    def test_offline_and_stale_never_claim_the_air_is_good(self):
        out = self.ask("Quelle est la qualité de l'air ?", GOOD, online=False)
        self.assertIn('Je ne vois pas le capteur', out['text'])
        self.assertEqual(out['quality'], 'unknown')
        out = self.ask('How is the air?', GOOD, stale=True)
        self.assertIn('My last reading is old', out['text'])
        # A direct question about the device still gets its answer while the monitor is away.
        self.assertIn('AirGradient ONE', self.ask('Quel capteur ?', GOOD, online=False)['text'])

    def test_unclear_question_lists_examples(self):
        out = self.ask('Quelle heure est-il ?')
        self.assertEqual(out['intent'], 'unclear')
        self.assertIn("Je n'ai pas compris", out['text'])
        self.assertIn("Quelle est la qualité de l'air", out['text'])
        self.assertIn('did not understand', self.ask('What time is it?')['text'])

    def test_answer_is_also_ready_to_be_spoken(self):
        out = self.ask('Y a-t-il trop de CO2 ?', DANGER)
        self.assertIn('dioxyde de carbone', out['say'])
        out = self.ask('Is there too much CO2?', DANGER)
        self.assertIn('carbon dioxide', out['say'])
        self.assertNotIn('CO2', out['say'])
        for text, intent, _ in PHRASES:
            if intent == 'threshold':
                continue
            with self.subTest(text=text):
                self.assertTrue(self.ask(text)['say'].strip())

    def test_missing_measurement_never_gives_an_all_clear(self):
        # The bench saw a real reading with CO2 and no PM2.5: it must not say the air has no particles.
        only_co2 = {'rco2': 700.0}
        out = self.ask("Quelle est la qualité de l'air ?", only_co2)
        self.assertIn('ne vois pas la mesure des particules', out['text'])
        self.assertNotIn("L'air est bon. Je ne vois ni", out['text'])
        self.assertEqual(out['missing'], ['pm'])
        self.assertIn('ne peux pas dire', self.ask('Y a-t-il des particules ?', only_co2)['text'])
        out = self.ask('Y a-t-il trop de CO2 ?', {'pm02': 120.0})
        self.assertIn('ne vois pas la mesure du CO2', out['text'])
        self.assertEqual(out['missing'], ['co2'])
        out = self.ask('How is the air?', {})
        self.assertIn('cannot see the sensor', out['text'])

    def test_bad_particles_keep_a_rising_co2_cause(self):
        out = self.ask("Quelle est la qualité de l'air ?", {'pm02': 700.0, 'rco2': 1100.0})
        self.assertIn('particules', out['text'])
        self.assertIn('CO2 monte', out['text'])
        self.assertEqual(out['causes'], ['pm', 'co2'])


if __name__ == '__main__':
    unittest.main()
