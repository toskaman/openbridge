# SPDX-License-Identifier: AGPL-3.0-only
"""What the owner can ask about the air, and what the answer must say.

Every sentence below is a real question shape: varied word order, missing accents, synonyms, French and English.
The answers are checked to give a plain judgement (bon / moyen / mauvais) and an action, never a measurement.
"""
import re
import unittest

from src import airquality_qa


GOOD = {'pm02': 120.0, 'rco2': 700.0}
PM_MEDIUM = {'pm02': 320.0, 'rco2': 700.0}
CO2_MEDIUM = {'pm02': 120.0, 'rco2': 1100.0}
PM_BAD = {'pm02': 700.0, 'rco2': 800.0}
CO2_BAD = {'pm02': 120.0, 'rco2': 1650.0}
DANGER = {'pm02': 120.0, 'rco2': 1900.0}
BOTH_BAD = {'pm02': 700.0, 'rco2': 1650.0}

# (question, expected intent, expected language)
PHRASES = [
    # French: status, with accents, without accents, with word-order variants.
    ("Quelle est la qualité de l'air ?", 'status', 'fr'),
    ("Quel est la qualité de l'air ?", 'status', 'fr'),
    ("Comment est l'air ?", 'status', 'fr'),
    ("Comment va la qualité de l'air ?", 'status', 'fr'),
    ("L'air est-il bon ?", 'status', 'fr'),
    ("Est-ce que l'air est sain ?", 'status', 'fr'),
    ("Est ce que l air est bon ?", 'status', 'fr'),
    ("Je peux respirer ?", 'status', 'fr'),
    ("Est-ce que c'est dangereux ?", 'status', 'fr'),
    ("C'est bon ?", 'status', 'fr'),
    ("Est-ce qu'il y a assez d'air ?", 'status', 'fr'),
    ("Est-ce que l'air est mauvais dans la chambre ?", 'status', 'fr'),
    ("Quelle est la qualite de l air", 'status', 'fr'),
    # French: particles.
    ("Y a-t-il des particules ?", 'pm', 'fr'),
    ("Il y a de la poussière ?", 'pm', 'fr'),
    ("Quelqu'un fume ?", 'pm', 'fr'),
    ("Est-ce que quelqu'un vapote ?", 'pm', 'fr'),
    ("Il y a de la fumée dans la pièce ?", 'pm', 'fr'),
    ("Il y a des particules dans l'air ?", 'pm', 'fr'),
    ("Quel est le niveau de particules ?", 'pm', 'fr'),
    # French: CO2.
    ("Y a-t-il trop de CO2 ?", 'co2', 'fr'),
    ("Le dioxyde de carbone est élevé ?", 'co2', 'fr'),
    ("Est-ce qu'il y a trop de dioxyde de carbone ?", 'co2', 'fr'),
    ("Le CO2 monte ?", 'co2', 'fr'),
    # French: action, why, health, device, threshold, greetings.
    ("Faut-il ouvrir la fenêtre ?", 'action', 'fr'),
    ("Qu'est-ce que je dois faire ?", 'action', 'fr'),
    ("Comment améliorer l'air ?", 'action', 'fr'),
    ("Comment aérer la pièce ?", 'action', 'fr'),
    ("Ouvre la fenêtre", 'action', 'fr'),
    ("Ouvre la porte", 'action', 'fr'),
    ("Puis-je dormir ici ?", 'unclear', 'fr'),
    ("Can my dog stay?", 'unclear', 'en'),
    ("Il faut aérer ?", 'action', 'fr'),
    ("Je dois ouvrir les fenêtres ?", 'action', 'fr'),
    ("La pièce est bien aérée ?", 'action', 'fr'),
    ("Pourquoi l'air est mauvais ?", 'why', 'fr'),
    ("Pourquoi il y a du CO2 ?", 'why', 'fr'),
    ("Mon bébé peut rester ?", 'health', 'fr'),
    ("Est-ce que c'est sûr pour un enfant ?", 'health', 'fr'),
    ("Quel capteur utilisez-vous ?", 'device', 'fr'),
    ("Quels sont les seuils ?", 'threshold', 'fr'),
    ("Bonjour", 'greeting', 'fr'),
    ("Merci", 'thanks', 'fr'),
    # English.
    ("How is the air?", 'status', 'en'),
    ("What is the air quality?", 'status', 'en'),
    ("Is the air good?", 'status', 'en'),
    ("Can I breathe?", 'status', 'en'),
    ("Is it safe?", 'status', 'en'),
    ("Are there particles?", 'pm', 'en'),
    ("Is there smoke?", 'pm', 'en'),
    ("Is someone vaping?", 'pm', 'en'),
    ("Is there dust?", 'pm', 'en'),
    ("Is there too much CO2?", 'co2', 'en'),
    ("Should I open the windows?", 'action', 'en'),
    ("What should I do?", 'action', 'en'),
    ("How can I improve the air?", 'action', 'en'),
    ("Why is the air bad?", 'why', 'en'),
    ("Is it safe for my baby?", 'health', 'en'),
    ("Which sensor do you read?", 'device', 'en'),
    ("What are the limits?", 'threshold', 'en'),
    ("Hello", 'greeting', 'en'),
    ("Thanks", 'thanks', 'en'),
    # Sentences that are not about the air: they must say they did not understand.
    ("Quelle heure est-il ?", 'unclear', 'fr'),
    ("Qu'est-ce que tu manges ?", 'unclear', 'fr'),
    ("What time is it?", 'unclear', 'en'),
]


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
            if intent == 'threshold':
                continue
            for metrics in (GOOD, PM_MEDIUM, CO2_MEDIUM, PM_BAD, CO2_BAD, DANGER, BOTH_BAD):
                with self.subTest(text=text, metrics=metrics):
                    out = self.ask(text, metrics)
                    self.assertIsNone(digits_outside_co2(out['text']), out['text'])
                    self.assertIsNone(digits_outside_co2(out['say']), out['say'])
        # A partial reading must stay number-free too.
        for metrics in ({'rco2': 700.0}, {'pm02': 120.0}):
            for text, intent, _ in PHRASES:
                if intent == 'threshold':
                    continue
                with self.subTest(text=text, metrics=metrics):
                    out = self.ask(text, metrics)
                    self.assertIsNone(digits_outside_co2(out['text']), out['text'])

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
