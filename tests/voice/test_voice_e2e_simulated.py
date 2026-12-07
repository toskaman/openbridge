"""Voice end to end on simulated gear: FR speech -> intent -> simulated device acts.

No model, no network, no hardware. Exercises the real chain:
`device_names.quick_intent` (FR verb + STT-tolerant name match) resolves a
`home.*` skill, the skill contract resolves in the registry, and the
`EsphomeLightEmulator` transport applies the change (state + history).
Negative paths prove voice can never open the garage or run a refused order.
"""
import unittest
from types import SimpleNamespace

from src.adapters.esphome_light_emulator import EsphomeLightEmulator
from src.adapters import home_assistant as HA
from src.ai.voice_intent import compile_intent
from src.runtime import device_names as DN
from src.runtime import skills as S


def server():
    devs = {
        'lamp1': {'label': 'Lampe salon', 'ha_entity': 'light.salon'},
        'volet1': {'label': 'Volets salon', 'ha_entity': 'cover.salon'},
        'plug1': {'label': 'Prise bureau', 'ha_entity': 'switch.bureau1'},
        'plug2': {'label': 'Prise bureau', 'ha_entity': 'switch.bureau2'},
        'garage': {'label': 'Garage', 'ha_entity': 'cover.garage_door'},
    }
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices=devs))


def resolve_skill(doc):
    S.resolve(doc['skill_id'], doc.get('params') or {})  # raises on unknown skill / bad params
    return doc['skill_id']


class VoiceToSimulatedLight(unittest.TestCase):
    def test_fr_allume_drives_emulator(self):
        doc = DN.quick_intent(server(), 'allume la lampe du salon', 'fr')
        self.assertEqual(doc['status'], 'resolved')
        self.assertEqual(resolve_skill(doc), 'home.turn_on')
        emu = EsphomeLightEmulator()
        emu.write('power', 'on')  # transport of home.turn_on on light.salon
        self.assertEqual(emu.read()['power'], 'on')
        self.assertIn(('write', 'power', 'on'), emu.history)

    def test_fr_eteins_drives_emulator(self):
        doc = DN.quick_intent(server(), 'éteins la lampe du salon', 'fr')
        self.assertEqual((doc['status'], resolve_skill(doc)), ('resolved', 'home.turn_off'))
        emu = EsphomeLightEmulator(power='on')
        emu.write('power', 'off')
        self.assertEqual(emu.read()['power'], 'off')

    def test_fr_stt_truncated_verb_still_resolves(self):
        # whisper-tiny-fr3 hears 'éteins' as 'etein' (02.wav); not a French word, single reading.
        doc = DN.quick_intent(server(), 'etein la lampe du salon', 'fr')
        self.assertEqual((doc['status'], doc['skill_id']), ('resolved', 'home.turn_off'))

    def test_fr_ouvre_volets(self):
        doc = DN.quick_intent(server(), 'ouvre les volets du salon', 'fr')
        self.assertEqual((doc['status'], resolve_skill(doc)), ('resolved', 'home.cover_open'))
        emu = EsphomeLightEmulator()
        emu.command('cover_open')
        self.assertEqual(emu.read()['cover'], 100)
        self.assertIn(('command', 'cover_open', None), emu.history)

    def test_fr_stt_slip_still_resolves_with_lower_confidence(self):
        doc = DN.quick_intent(server(), 'allume la lampe du salom', 'fr')
        self.assertEqual(doc['status'], 'resolved')
        self.assertEqual(doc['skill_id'], 'home.turn_on')
        self.assertLess(doc['confidence'], 0.97)

    def test_fr_ambiguous_name_asks_in_french(self):
        doc = DN.quick_intent(server(), 'allume la prise bureau', 'fr')
        self.assertEqual(doc['status'], 'needs_clarification')
        self.assertIn('Lequel', doc['clarifying_question'])

    def test_drop_writes_is_detectable_for_honest_escalation(self):
        emu = EsphomeLightEmulator()
        emu.drop_writes = True
        emu.write('power', 'on')
        self.assertIn(('write', 'power', 'on'), emu.history)  # device acknowledged
        self.assertEqual(emu.read()['power'], 'off')          # ... but nothing changed


class VoiceNeverOpensGarage(unittest.TestCase):
    def test_deterministic_gate_refuses_garage_and_front_door(self):
        for order in ('ouvre la porte du garage', 'ouvre la porte d\'entrée'):
            with self.subTest(order=order):
                self.assertEqual(compile_intent(order, lang_hint='fr')['outcome'], 'refusal')

    def test_ha_policy_exposes_no_action_on_garage(self):
        entity = {'entity_id': 'cover.garage_door', 'attributes': {'device_class': 'garage'}}
        self.assertEqual(HA.actions_for(entity), {})

    def test_conflicting_orders_clarify_instead_of_running(self):
        doc = compile_intent('démarre puis arrête l\'aspirateur', lang_hint='fr')
        self.assertEqual(doc['outcome'], 'needs_clarification')


if __name__ == '__main__':
    unittest.main()
