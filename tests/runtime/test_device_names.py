"""Your names for your devices, understood in typed and spoken orders (SIMULATED_VERIFIED: registry world, fake runners)."""
import json
import unittest

from src.fabric.contracts import DeviceObservation, Identifier, now
from src.runtime import command as CMD
from src.runtime import device_names as DN
from src.runtime import primitives as P
from src.runtime.api_v2 import executor, router
from src.runtime.primitives import Executor
from tests.runtime.test_routing import Clock, world


def add(reg, ident, category, label, ha=None):
    k = reg.upsert([Identifier('mac_global', ident, True)], category=category, label=label,
                   observations=[DeviceObservation('model', label, 'LAN', 'LAN', now(), False)])
    if ha:
        reg.devices[k]['ha_entity'] = ha
    return k


class Names(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        reg = self.server.fabric_registry
        self.pc1 = add(reg, 'op-pc1', 'computer', 'DESKTOP-38SCKI9')
        self.pc2 = add(reg, 'op-pc2', 'computer', 'DESKTOP-8VNCLHU')
        self.usb1 = add(reg, 'op-usb1', 'plug', 'Multiprise USB 1', ha='switch.multiprise_usb_1')
        self.usb2 = add(reg, 'op-usb2', 'plug', 'Multiprise USB 2', ha='switch.multiprise_usb_2')
        self.server.fabric_snapshot = reg.snapshot()
        router(self.server).clock = self.clock
        self.ran = []

        def fake(self_, key, params):
            self.ran.append((key, dict(params)))
            return 'VERIFIED', 'off', 'on', True, {}
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, ha_set=fake)

    def name(self, key, **kw):
        return DN.api_set(self.server, dict(device_key=key, **kw))

    # ---------- words ----------
    def test_words_ignore_case_accents_articles_spaces_and_read_numbers(self):
        self.assertEqual(DN.tokens('Démarre le PC1'), ['demarre', 'pc', '1'])
        self.assertEqual(DN.tokens('démarre le pc un'), ['demarre', 'pc', '1'])
        self.assertEqual(DN.tokens("Allume l'écran du Salon, s'il te plaît"), ['allume', 'ecran', 'salon', 'il', 'te', 'plait'])
        self.assertEqual(DN.verb_of('peux-tu éteindre la TV'), 'off')
        self.assertEqual(DN.verb_of('turn on the lamp'), 'on')
        self.assertIsNone(DN.verb_of('quelle heure est-il'))
        self.assertEqual(DN.match_score(DN.tokens('Port USB 1'), DN.tokens('allume le port usb 2'))[0], 0)   # never another number
        self.assertEqual(DN.match_score(DN.tokens('Port USB lampe'), DN.tokens('allume le port usb lamp'))[0], 1)
        self.assertEqual(DN.match_score(DN.tokens('the entrance TV'), DN.tokens('open the entrance blind'))[0], 0)  # a room word is not a substring slip
        self.assertEqual(DN.match_score(DN.tokens('the living room TV'), DN.tokens('turn on the living room PC'))[0], 0)  # two letters are another device
        self.assertEqual(DN.match_score(DN.tokens('the bedroom fan'), DN.tokens('turn on the bedroom van'))[0], 0)  # a three-letter word is not a slip
        self.assertEqual(DN.match_score(DN.tokens('the living room lamp'), DN.tokens('turn on the living room lamb'))[0], 0)  # nor a four-letter word
        self.assertEqual(DN.match_score(DN.tokens('the bedroom lock'), DN.tokens('turn on the bedroom look'))[0], 0)
        self.assertEqual(DN.match_score(DN.tokens('the bedroom fan'), DN.tokens('turn on the bedroom fans'))[0], 1)  # a plural is a real slip

    # ---------- store ----------
    def test_rename_shows_everywhere_and_keeps_the_original(self):
        self.name(self.pc1, name='PC1', aliases='Bureau, PC du bureau', voice=True, wol_mac='3c-52-82-12-34-56')
        d = self.server.fabric_registry.devices[self.pc1]
        self.assertEqual((d['label'], d['original_label'], d['aliases']), ('PC1', 'DESKTOP-38SCKI9', ['Bureau', 'PC du bureau']))
        snap = next(x for x in self.server.fabric_snapshot['devices'] if x['key'] == self.pc1)
        self.assertEqual((snap['label'], snap['voice_orders']), ('PC1', True))
        st = DN.api_state(self.server)['names'][0]
        self.assertEqual((st['wol_mac'], st['original_label']), ('3C:52:82:12:34:56', 'DESKTOP-38SCKI9'))
        self.name(self.pc1, name='')                                    # back to the discovered name
        self.assertEqual(self.server.fabric_registry.devices[self.pc1]['label'], 'DESKTOP-38SCKI9')

    def test_names_are_checked(self):
        self.name(self.pc1, name='PC1')
        for body, status in (({'name': 'pc 1'}, 409), ({'name': 'x' * 41}, 400), ({'aliases': ['a'] * 0 + [f'n{i}' for i in range(9)]}, 400),
                             ({'wol_mac': 'nope'}, 400), ({'voice': 'yes'}, 400), ({'name': '!!!'}, 400)):
            with self.assertRaises(DN.NameError_) as e:
                self.name(self.pc2, **body)
            self.assertEqual(e.exception.status, status, body)
        with self.assertRaises(DN.NameError_):
            self.name(self.usb1, wol_mac='3C:52:82:12:34:56')            # Wake-on-LAN is for computers
        with self.assertRaises(DN.NameError_) as e:
            DN.api_set(self.server, {'device_key': 'dev-nope', 'name': 'x'})
        self.assertEqual(e.exception.status, 404)

    # ---------- orders ----------
    def test_orders_find_the_named_device(self):
        self.name(self.pc1, name='PC1')
        self.name(self.pc2, name='PC2')
        self.name(self.usb1, name='Port USB 1', aliases=['Port USB lampe'])
        self.name(self.usb2, name='Port USB 2')
        cases = [('Démarre le PC1', 'pc.wake', self.pc1), ('démarre le pc deux', 'pc.wake', self.pc2),
                 ('Allume le port USB 1', 'home.turn_on', self.usb1), ('allume le port usb lampe', 'home.turn_on', self.usb1),
                 ('éteins le port USB 2', 'home.turn_off', self.usb2), ('turn off usb port lamp', 'home.turn_off', self.usb1)]  # EN word order + lamp alias resolve via canonical vocab (22/12)
        for text, skill, key in cases:
            doc = DN.quick_intent(self.server, text, 'fr')
            if skill is None:
                self.assertIsNone(doc, text)                             # word order differs: other parsers take over
                continue
            self.assertEqual((doc['status'], doc['skill_id'], doc['targets'][0]['ref']), ('resolved', skill, key), text)
        off = DN.quick_intent(self.server, 'éteins le PC1', 'fr')
        self.assertEqual(off['status'], 'unsupported')                   # a PC shutdown always needs the PC
        self.assertIsNone(DN.quick_intent(self.server, 'allume la lumière de la cuisine', 'fr'))
        self.assertIsNone(DN.quick_intent(self.server, 'allume le PC1 puis lance la musique sur la télé', 'fr'))   # a sentence

    def test_speech_to_text_spelling_still_finds_the_name(self):
        self.name(self.pc1, name='PC1')
        self.name(self.usb1, name='Port USB lampe')
        for heard, key in (('démarre le pé cé un', self.pc1), ('demarre le pece un', self.pc1),
                           ('allume le port u esse bé lampe', self.usb1), ('allume le port usb lamp', self.usb1)):
            doc = DN.quick_intent(self.server, heard, 'fr')
            self.assertEqual(doc['targets'][0]['ref'], key, heard)

    def test_two_devices_with_close_names_ask_which_one(self):
        self.name(self.usb1, name='Lampe salon')
        self.name(self.usb2, name='Lampe salon bis')
        doc = DN.quick_intent(self.server, 'allume lampe salon bis', 'fr')
        self.assertEqual(doc['targets'][0]['ref'], self.usb2)            # the longest exact name wins
        self.name(self.usb2, name='Lampe salons')
        doc = DN.quick_intent(self.server, 'allume lampe salon', 'fr')
        self.assertEqual(doc['targets'][0]['ref'], self.usb1)            # exact beats a near miss

    def test_any_parser_can_name_the_device_by_alias(self):
        self.name(self.usb1, name='Port USB lampe', aliases=['USB 1'])
        keys = CMD.resolve_targets([{'kind': 'device', 'ref': 'usb 1'}], self.server.fabric_registry.devices)
        self.assertEqual(keys, [self.usb1])

    def test_orders_run_from_a_companion_only_when_allowed(self):
        self.name(self.usb1, name='Port USB lampe')
        doc = DN.quick_intent(self.server, 'allume le port usb lampe', 'fr')
        self.assertIsNone(DN.run_if_allowed(self.server, doc, 'fr'))     # not allowed: reported only
        self.assertEqual(self.ran, [])
        self.name(self.usb1, name='Port USB lampe', voice=True)
        doc = DN.quick_intent(self.server, 'allume le port usb lampe', 'fr')
        status, text = DN.run_if_allowed(self.server, doc, 'fr')
        self.assertEqual((status, text), ('resolved', 'Port USB lampe: fait, vérifié'))
        self.assertEqual(self.ran, [(self.usb1, {'action': 'turn_on'})])

    def test_a_pc_without_its_mac_says_what_to_do(self):
        self.name(self.pc1, name='PC1', voice=True)
        doc = DN.quick_intent(self.server, 'démarre le PC un', 'fr')
        self.assertEqual(doc['outcome'], 'Démarrer PC1')
        status, text = DN.run_if_allowed(self.server, doc, 'fr')
        self.assertEqual((status, text), ('escalation_required', 'PC1: ajoutez son adresse MAC dans Renommer sur le PC pour le démarrer'))

    def test_wake_on_lan_packet(self):
        sent = []
        targets = P.wake_on_lan('3C:52:82:12:34:56', send=lambda pkt, t: sent.append((pkt, t)))
        self.assertEqual(targets, ['255.255.255.255:9', '255.255.255.255:7'])
        self.assertEqual(sent[0][0], b'\xff' * 6 + bytes.fromhex('3c5282123456') * 16)
        self.assertEqual(len(sent[0][0]), 102)


class CompanionTextOrderTests(unittest.TestCase):
    """Typed Companion orders: snapshot fallback, text bypass of voice_orders, local-down."""

    def setUp(self):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        reg = self.server.fabric_registry
        self.usb1 = add(reg, 'op-usb1', 'plug', 'Multiprise USB 1', ha='switch.multiprise_usb_1')
        self.server.fabric_snapshot = reg.snapshot()
        router(self.server).clock = self.clock
        self.ran = []

        def fake(self_, key, params):
            self.ran.append((key, dict(params)))
            return 'VERIFIED', 'off', 'on', True, {}
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, ha_set=fake)
        DN.api_set(self.server, {'device_key': self.usb1, 'name': 'Port USB 1'})   # voice_orders stays False

    def test_quick_intent_falls_back_to_snapshot_when_registry_empty(self):
        self.server.fabric_registry.devices = {}
        doc = DN.quick_intent(self.server, 'eteins le port usb 1', 'fr')
        self.assertEqual(doc['status'], 'resolved')
        self.assertEqual(doc['targets'], [{'kind': 'device', 'ref': self.usb1}])

    def test_run_if_allowed_text_bypass_and_voice_gate(self):
        doc = DN.quick_intent(self.server, 'eteins le port usb 1', 'fr')
        self.assertEqual(doc['status'], 'resolved')
        self.assertIsNone(DN.run_if_allowed(self.server, doc, 'fr'))   # voice gate: flag off -> must go through PC
        self.assertEqual(self.ran, [])
        ran = DN.run_if_allowed(self.server, doc, 'fr', allow_without_voice_flag=True, origin='companion-text')
        self.assertEqual(ran[0], 'resolved')
        self.assertTrue(any(k == self.usb1 for k, _ in self.ran))

    def test_run_if_allowed_high_risk_never_bypassed(self):
        doc = DN.quick_intent(self.server, 'eteins le port usb 1', 'fr')
        doc = dict(doc, risk_level='high')
        self.assertIsNone(DN.run_if_allowed(self.server, doc, 'fr', allow_without_voice_flag=True, origin='companion-text'))
        self.assertEqual(self.ran, [])

    def test_local_down_doc_resolves_device_name(self):
        devs = dict(self.server.fabric_registry.devices)
        doc = CMD._local_down_doc('eteins le port usb 1', 'fr', devs)
        self.assertEqual(doc['status'], 'resolved')
        self.assertEqual(doc['targets'], [{'kind': 'device', 'ref': self.usb1}])

    def test_tiers_surfaces_ready_error(self):
        class FakeTransport:
            last_ready_error = 'unreachable: Connection refused'
            last_ok = False

            def ready(self):
                return False
        self.server.command_low = FakeTransport()
        row = CMD.tiers(self.server)['low']
        self.assertFalse(row['ready'])
        self.assertEqual(row.get('ready_error'), 'unreachable: Connection refused')


if __name__ == '__main__':
    unittest.main()
