"""No microphone, network or real device required."""
import unittest

from tests.voice.companion_bench import replay
from tests.voice.french_noise import french_cases
from tests.voice.test_companion_phrasing import say


class FrenchOrders(unittest.TestCase):
    def test_orders_and_counterexamples(self):
        for row in french_cases():
            for path in ('text', 'voice', 'wake'):
                with self.subTest(case=row['id'], path=path):
                    out = replay(dict(row, path=path))
                    self.assertTrue(out['correct'], out)
                    if path != 'text':
                        self.assertFalse(replay(dict(row, path=path), enabled=False)['calls'])

    def test_noisy_polite_forms(self):
        for phrase, action, target in (
            ("S'il te plaît t'ouvre les volets du salon", 'cover_open', 'blinds'),
            ("Si il te plaît ouvre les volets du salon", 'cover_open', 'blinds'),
            ("Si il vous plaît, fermez les volets du salon", 'cover_close', 'blinds'),
            ("J'aimerais que tu éteignes la lampe du bureau", 'turn_off', 'bureau'),
            ("La lampe du bureau, peux-tu l'éteindre s'il te plaît ?", 'turn_off', 'bureau'),
            ("Peux-tu me remonter les volets du salon ?", 'cover_open', 'blinds'),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['calls'], [('home.' + action, target)])
                for suffix in (' si je pars', ' sinon la télé', ' après le dîner', ' demain', ' non annule'):
                    self.assertFalse(say(phrase + suffix)['calls'])

    def test_spoken_repetition_at_request_boundary(self):
        for phrase, action, target in (
            ("Veut-tu bien allumer la lumière du bureau ?", 'turn_on', 'bureau'),
            ("Vous voulez-vous bien éteindre la télé du salon ?", 'turn_off', 'tv'),
            ("Tu veux-tu bien ouvrir les volets du salon ?", 'cover_open', 'blinds'),
            ("Peux-tu bien allumer la lampe du salon ?", 'turn_on', 'salon'),
            ("Tu peux bien allumer la lampe du bureau ?", 'turn_on', 'bureau'),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['calls'], [('home.' + action, target)])
                for suffix in (' mais pas maintenant', ' si je pars', ' dans cinq minutes', ' ou la télé'):
                    self.assertFalse(say(phrase + suffix)['calls'])
        for phrase in ("Vous voulez-vous bien ne pas éteindre la télé du salon",
                       "Tu peux bien voir que la lampe du salon est allumée",
                       "Si tu veux bien allumer la lampe du bureau", "Il veut bien allumer la lampe du salon",
                       "Veut-tu bien ouvrir la porte du garage", "Tu peux bien éteindre le PC du bureau"):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase)['calls'])

    def test_inversion_homophones_require_an_explicit_action(self):
        for phrase, action, target in (
            ("La lampe du bureau peut-tu l'éteindre ?", "turn_off", "bureau"),
            ("La télée du salon pourrait tu l'alumer ?", "turn_on", "tv"),
            ("Peut-tu ouvrir les volets du salon ?", "cover_open", "blinds"),
            ("Pourrait-tu allumer la lampe du salon ?", "turn_on", "salon"),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['calls'], [('home.' + action, target)])
                self.assertFalse(say(phrase + " si je rentre")['calls'])
        for phrase in ("La lampe du bureau peut tue l'éteindre", "La lampe du bureau peut-tu les tindre",
                       "La lampe du bureau peut-il l'éteindre", "La lampe du bureau peut-tu l'éteindre demain",
                       "La télé du salon pourrait être allumée", "La lampe du bureau peut-tu ne pas l'éteindre"):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase)['calls'])

    def test_questions_for_uncertain_noisy_words(self):
        for phrase in ("Mentre les volets du salon", "Montrent les volets du salon",
                       "S'il te plaît toujours les volets du salon", "Mets la lumière du bureau en arche",
                       "Est-ce que tu veux bien étendre la télé du salon", "Mais la langue du salon à l'arrêt"):
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['actual'], 'clarify')

    def test_conditionals_are_not_polite_requests(self):
        for phrase in ("Si il ouvre les volets du salon", "Si tu ouvres les volets du salon",
                       "Si il te plaît ouvre les volets du salon si je pars", "T'ouvre les volets du salon",
                       "J'aimerais que tu allumes le PC du bureau", "Si il te plaît ouvre la porte du garage",
                       "S'il te plaît t'ouvre la porte d'entrée", "Si il te plaît ne ferme pas les volets"):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase)['calls'])

    def test_uncertain_requests(self):
        for text in ("J'aimerais que tu ouvres le garage", "Veux-tu bien déverrouiller la porte",
                     "La lampe du bureau, peux-tu les éteindre", "La télé du salon, pourrais-tu la fermer",
                     "J'aimerais que tu allumes la lampe du salon demain",
                     "Il a dit j'aimerais que tu fermes les volets du salon",
                     "Veux-tu bien éteindre le PC du bureau", "La télé du salon, pourrais-tu l'allumer à midi",
                     "La lampe du bureau, peux-tu éteindre la télé du salon", "J'aimerais que tu éteignes tout"):
            with self.subTest(text=text):
                self.assertFalse(say(text)['calls'])


class FrenchAudio(unittest.TestCase):
    def test_replay_checks_pairs_and_ignores_saved_verdicts(self):
        from dev.stt_french_noise import rescore, PROFILES
        rows = []
        for case in list(french_cases()) + [dict(id='background-' + k) for k in PROFILES]:
            for kind in PROFILES:
                if case['id'].startswith('background-') and case['id'] != 'background-' + kind:
                    continue
                for decoder in ('standard', 'vocabulary'):
                    rows.append(dict(id=case['id'], profile=kind, decoder=decoder, pcm_sha256='0'*64,
                                     heard=case.get('transcript', ''), voice='Julie', snr=None,
                                     wrong=True, actual='execute'))
        results = rescore(rows)
        self.assertEqual(len(results), 264)
        self.assertFalse(any(item['wrong'] for item in results))
        self.assertFalse(results[-1]['calls'])
        with self.assertRaises(ValueError):
            rescore(rows[:-1])
        with self.assertRaises(ValueError):
            rescore(rows + rows[:1])
        rows[-1]['pcm_sha256'] = '1'*64
        with self.assertRaises(ValueError):
            rescore(rows)

    def test_paired_noise(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Local benchmark requires NumPy")
        from dev.stt_french_noise import mix
        voice = (2000 * np.sin(np.arange(32000) / 8)).astype('<i2').tobytes()
        background = (1000 * np.cos(np.arange(25000) / 13)).astype('<i2').tobytes()
        self.assertEqual(mix(voice, 'clean', 10, background, 1), voice)
        signals = set()
        for kind in ('fan', 'clatter', 'babble'):
            with self.subTest(kind=kind):
                data = mix(voice, kind, 10, background, 1)
                self.assertEqual(data, mix(voice, kind, 10, background, 1))
                self.assertEqual(len(data), len(voice))
                signals.add(data)
                x = np.frombuffer(voice, '<i2').astype(float)
                noise = np.frombuffer(data, '<i2') - x
                self.assertAlmostEqual(10 * np.log10(x.dot(x) / noise.dot(noise)), 10, places=1)
        self.assertEqual(len(signals), 3)
