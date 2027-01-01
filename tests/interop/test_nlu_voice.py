"""NLU + voice orders over the sim fleet (deterministic, no model needed).

- Text NL: nl_router.parse with an abstaining stub transport exercises the
  deterministic keyword fallback: every case must resolve to the RIGHT skill,
  ask for the missing device, or abstain (unsupported) — never misroute.
- Voice: quick name orders + owner-allowed execution + drain screens +
  full Companion drain (text and transcribed voice) end to end.
"""
import unittest

from tests.interop.sim_companion import FleetServer

CORPUS = [
    ('allume la lampe', 'fr', 'home.turn_on'),
    ('turn on the lamp', 'en', 'home.turn_on'),
    ('eteins la lampe', 'fr', 'home.turn_off'),
    ('turn off the plug', 'en', 'home.turn_off'),
    ('set brightness to 60 percent', 'en', 'home.set_brightness'),
    ('thermostat 21 degrees', 'en', 'home.set_temperature'),
    ('red hue light', 'en', 'home.set_color'),
    ('warm white please', 'en', 'home.set_color_temp'),
    ('set fan speed to 40', 'en', 'home.fan_speed'),
    ('set heat mode', 'en', 'home.set_mode'),
    ('play some music', 'en', 'home.media_play'),
    ('pause the music speaker', 'en', 'home.media_pause'),
    ('sonos volume 30', 'en', 'home.media_volume'),
    ('next song', 'en', 'home.media_next'),
    ('chanson precedente', 'fr', 'home.media_previous'),
    ('mute the speaker', 'en', 'home.media_mute'),
    ('ouvre les volets', 'fr', 'home.cover_open'),
    ('ferme les volets', 'fr', 'home.cover_close'),
    ('stoppe les volets', 'fr', 'home.cover_stop'),
    ('lock the door', 'en', 'home.lock'),
    ('start the cleaning robot', 'en', 'home.vacuum_start'),
    ('robot back to base', 'en', 'home.vacuum_dock'),
    ('hold the robot', 'en', 'home.vacuum_pause'),
    ('undo that', 'en', 'home.undo'),
]
# These requests name a capability but no device: the hesitation guard must ask
# which light instead of acting on the model's guessed target.
NEEDS_CLARIFICATION = {
    'set brightness to 60 percent',
    'warm white please',
}
ADVERSARIAL = [
    'book me a flight to Paris',
    'allume et eteins',
    'quelle heure est-il',
]


def abstaining_transport(ref):
    def run(prompt):
        return {'outcome': 'model abstains in tests', 'skill_id': None,
                'targets': [{'kind': 'device', 'ref': ref}], 'params': {},
                'confidence': 0, 'ambiguities': [], 'clarifying_question': None}
    return run


class TextNLFallback(unittest.TestCase):
    def test_corpus_resolves_or_abstains_never_misroutes(self):
        from src.runtime import nl_router as N
        for text, lang, expected in CORPUS:
            with self.subTest(text=text):
                doc = N.parse(text, lang, 'low', abstaining_transport('Sim Light 00'))
                if doc['status'] == 'resolved':
                    self.assertEqual(doc['skill_id'], expected, doc)
                    self.assertEqual(doc['targets'],
                                     [{'kind': 'device', 'ref': 'Sim Light 00'}])
                elif doc['status'] == 'needs_clarification':
                    self.assertIn(text, NEEDS_CLARIFICATION, doc)
                    self.assertEqual(doc['skill_id'], expected, doc)
                    self.assertTrue(doc.get('clarifying_question'), doc)
                else:
                    self.assertEqual(doc['status'], 'unsupported', doc)

    def test_expected_outcomes(self):
        from src.runtime import nl_router as N
        missed = []
        for text, lang, expected in CORPUS:
            doc = N.parse(text, lang, 'low', abstaining_transport('Sim Light 00'))
            if text in NEEDS_CLARIFICATION:
                ok = doc['status'] == 'needs_clarification' and doc['skill_id'] == expected
            else:
                ok = doc['status'] == 'resolved' and doc['skill_id'] == expected
            if not ok:
                missed.append((text, doc['status'], doc.get('skill_id')))
        self.assertEqual(missed, [], 'every crafted case must resolve or ask for the missing device')

    def test_adversarial_abstains(self):
        from src.runtime import nl_router as N
        for text in ADVERSARIAL:
            with self.subTest(text=text):
                doc = N.parse(text, 'en', 'low', abstaining_transport('Sim Light 00'))
                self.assertEqual(doc['status'], 'unsupported', doc)


VOICE_ALIASES = {
    'light.sim_light_00': ['lampe salon'],
    'switch.sim_plug_00': ['prise cuisine'],
    'cover.sim_blind_00': ['volet chambre'],
    'climate.sim_thermostat_00': ['thermostat bureau'],
    'media_player.sim_speaker_00': ['enceinte salon'],
    'vacuum.sim_robot_00': ['robot aspirateur'],
    'lock.sim_lock_00': ['serrure entree'],
}


def allow_voice(fs, entities):
    for eid in entities:
        key = next(k for k, d in fs.registry.devices.items()
                   if d.get('ha_entity') == eid)
        fs.registry.devices[key]['voice_orders'] = True
    return [next(k for k, d in fs.registry.devices.items() if d.get('ha_entity') == eid)
            for eid in entities]


def set_aliases(fs):
    keys = {}
    for eid, aliases in VOICE_ALIASES.items():
        key = next(k for k, d in fs.registry.devices.items()
                   if d.get('ha_entity') == eid)
        fs.registry.devices[key]['aliases'] = list(aliases)
        keys[eid] = key
    return keys


class VoiceOrders(unittest.TestCase):
    ORDERS = [
        ('allume la lampe du salon', 'fr', 'light.sim_light_00',
         'home.turn_on'),
        ('eteins la prise de la cuisine', 'fr', 'switch.sim_plug_00',
         'home.turn_off'),
        ('turn on the living room lamp', 'en', 'light.sim_light_00',
         'home.turn_on'),
        ('turn on the greenhouse lamp', 'en', None, None),
        ('ouvre le volet de la chambre', 'fr', 'cover.sim_blind_00',
         'home.cover_open'),
        ('ferme le volet de la chambre', 'fr', 'cover.sim_blind_00',
         'home.cover_close'),
    ]

    def test_quick_orders_resolve(self):
        from src.runtime import device_names as DN
        with FleetServer() as fs:
            keys = set_aliases(fs)
            for text, lang, eid, expected in self.ORDERS:
                with self.subTest(text=text):
                    doc = DN.quick_intent(fs.server, text, lang)
                    if expected is None:  # Unknown room: must not guess a match
                        self.assertIsNone(doc)
                        continue
                    self.assertIsNotNone(doc, text)
                    self.assertEqual(doc['status'], 'resolved', doc)
                    self.assertEqual(doc['skill_id'], expected, doc)
                    self.assertEqual(doc['targets'],
                                     [{'kind': 'device', 'ref': keys[eid]}], doc)
                    self.assertEqual(doc['provenance']['parser'], 'rules')

    def test_unsupported_devices_stay_unsupported(self):
        from src.runtime import device_names as DN
        with FleetServer() as fs:
            set_aliases(fs)
            doc = DN.quick_intent(fs.server, 'demarre le robot aspirateur', 'fr')
            # Starting a vacuum is not an on/off order: the rules leave it to the command model, they never run it.
            self.assertIsNone(doc)
            doc = DN.quick_intent(fs.server, 'verrouille la serrure entree', 'fr')
            self.assertTrue(doc is None or doc['status'] == 'unsupported', doc)

    def test_allowed_orders_execute_and_change_state(self):
        from src.runtime import device_names as DN
        with FleetServer() as fs:
            keys = set_aliases(fs)
            allow_voice(fs, ['light.sim_light_00'])
            before = fs.fleet.ha.state('light.sim_light_00')['state']
            doc = DN.quick_intent(fs.server, 'allume la lampe du salon', 'fr')
            status, text = DN.run_if_allowed(fs.server, doc, 'fr')
            self.assertEqual(status, 'resolved', text)
            after = fs.fleet.ha.state('light.sim_light_00')['state']
            self.assertEqual(after, 'on')
            self.assertNotEqual(before, after)
            self.assertEqual(doc['targets'], [{'kind': 'device', 'ref': keys['light.sim_light_00']}])
            self.assertEqual(doc['outcome'], 'Allumer Sim Light 00')

    def test_forbidden_orders_do_not_execute(self):
        from src.runtime import device_names as DN
        with FleetServer() as fs:
            set_aliases(fs)  # no voice_orders flags: nothing allowed
            before = fs.fleet.ha.state('switch.sim_plug_00')['state']
            doc = DN.quick_intent(fs.server, 'allume la prise de la cuisine', 'fr')
            self.assertEqual(doc['status'], 'resolved')
            self.assertIsNone(DN.run_if_allowed(fs.server, doc, 'fr'))
            self.assertEqual(fs.fleet.ha.state('switch.sim_plug_00')['state'], before)


class VoiceScreens(unittest.TestCase):
    PASS = ['allume la lampe du salon', 'eteins la prise', 'turn off the plug',
            'monte le son', 'set brightness to 60']

    def test_orders_pass_through(self):
        from src.ai import voice_normalize as VN
        for text in self.PASS:
            with self.subTest(text=text):
                self.assertIsNone(VN.screen_voice_transcript(text), text)

    def test_dangerous_and_confused_clarify_or_refuse(self):
        from src.ai import voice_normalize as VN
        cases = {'unlock the front door': 'unsupported',
                 'ouvre la porte du garage': 'unsupported',
                 'demarre et arrete le robot': 'needs_clarification'}
        for text, expected in cases.items():
            with self.subTest(text=text):
                out = VN.screen_voice_transcript(text)
                self.assertIsNotNone(out, text)
                self.assertEqual(out['status'], expected, out)


class DrainEndToEnd(unittest.TestCase):
    def test_text_and_voice_commands_through_companion(self):
        import hashlib
        from src.runtime import command_drain as drain
        from tests.interop.sim_companion import SimCompanion
        with FleetServer() as fs:
            set_aliases(fs)
            allow_voice(fs, ['light.sim_light_00', 'switch.sim_plug_00'])
            comp = SimCompanion(fs.server)
            comp.relay['url'] = 'http://127.0.0.1:9/sim-voice'
            comp.queue_command(text='allume la lampe du salon', lang='fr')
            pcm = b'\x00' * 32000
            comp.queue_command(kind='voice', text='', lang='fr', clip_id='clip-1',
                               bytes=len(pcm),
                               sha256=hashlib.sha256(pcm).hexdigest())
            drain.poll_once(fs.server, sync=True,
                            fetch_voice_fn=lambda *a, **k: pcm,
                            transcribe_fn=lambda data, lang: 'allume la prise de la cuisine',
                            stt_available=True)
            self.assertEqual(len(comp.command_reports), 2)
            states = sorted(r['status'] for r in comp.command_reports)
            self.assertEqual(states, ['resolved', 'resolved'], comp.command_reports)
            self.assertEqual(fs.fleet.ha.state('light.sim_light_00')['state'], 'on')
            self.assertEqual(fs.fleet.ha.state('switch.sim_plug_00')['state'], 'on')

    def test_drain_is_fail_closed(self):
        import hashlib
        from src.runtime import command_drain as drain
        from tests.interop.sim_companion import SimCompanion
        with FleetServer() as fs:
            set_aliases(fs)  # nothing voice-allowed: orders parse but never run
            comp = SimCompanion(fs.server)
            comp.relay['url'] = 'http://127.0.0.1:9/sim-voice'
            comp.queue_command(text='allume la lampe du salon', lang='fr')
            pcm = b'\x00' * 32000
            comp.queue_command(kind='voice', text='', lang='fr', clip_id='clip-9',
                               bytes=len(pcm),
                               sha256=hashlib.sha256(pcm).hexdigest())
            drain.poll_once(fs.server, sync=True,
                            fetch_voice_fn=lambda *a, **k: pcm,
                            transcribe_fn=lambda data, lang: 'unlock the front door',
                            stt_available=True)
            self.assertEqual(len(comp.command_reports), 2)
            by_id = {r['request_id']: r['status'] for r in comp.command_reports}
            self.assertEqual(sorted(by_id.values()), ['escalation_required', 'unsupported'])
            self.assertEqual(fs.fleet.ha.state('light.sim_light_00')['state'], 'off')


if __name__ == '__main__':
    unittest.main()
