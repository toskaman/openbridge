"""`openbridge ha say`: entity matching, and the v3 training data agrees with the skill registry."""
import sys
import unittest
from pathlib import Path

from src import cli
from src.runtime import skills as S

STATES = [{'entity_id': e, 'attributes': {'friendly_name': n}} for e, n in (
    ('light.kitchen_lights', 'Kitchen Lights'), ('light.bed_light', 'Bed Light'), ('light.ceiling_lights', 'Ceiling Lights'),
    ('media_player.living_room', 'Living Room'), ('media_player.bedroom', 'Bedroom'), ('lock.front_door', 'Front Door'),
    ('climate.ecobee', 'Ecobee'), ('cover.kitchen_window', 'Kitchen Window'), ('cover.garage_door', 'Garage Door'))]


class MatchEntities(unittest.TestCase):
    def m(self, ref, domains, kind='device'):
        return cli._match_entities(STATES, {'kind': kind, 'ref': ref}, domains)

    def test_names_and_rooms(self):
        self.assertEqual(self.m('kitchen light', ('light',)), ['light.kitchen_lights'])
        self.assertEqual(self.m('bedroom lamp', ('light',)), ['light.bed_light'])
        self.assertEqual(self.m('kitchen blinds', ('cover',)), ['cover.kitchen_window'])
        self.assertEqual(self.m('front door', ('lock',)), ['lock.front_door'])

    def test_default_device_of_a_kind(self):
        self.assertEqual(self.m('tv', ('media_player',)), ['media_player.living_room'])
        self.assertEqual(self.m('thermostat', ('climate',)), ['climate.ecobee'])
        self.assertEqual(self.m('unrelated thing', ('media_player',)), [])

    def test_default_device_is_scoped_to_the_requested_kind(self):
        mixed = [
            {'entity_id': 'light.living_room', 'attributes': {'friendly_name': 'Living Room Light'}},
            {'entity_id': 'media_player.bedroom', 'attributes': {'friendly_name': 'Bedroom TV'}},
        ]
        self.assertEqual(
            cli._match_entities(mixed, {'kind': 'device', 'ref': 'tv'},
                                ('light', 'switch', 'media_player')),
            ['media_player.bedroom'],
            'a known kind must pick its own domain, not a light named living room',
        )
        self.assertEqual(
            cli._match_entities([mixed[0]], {'kind': 'device', 'ref': 'tv'},
                                ('light', 'switch', 'media_player')),
            [],
            'no media player means no TV fallback, never a light',
        )
        player = [{'entity_id': 'media_player.bedroom', 'attributes': {'friendly_name': 'Bedroom TV'}}]
        for ref in ('light', 'lamp', 'plug', 'fan', 'cover', 'lock', 'air conditioning'):
            with self.subTest(ref=ref):
                self.assertEqual(
                    cli._match_entities(player, {'kind': 'device', 'ref': ref},
                                        ('light', 'switch', 'fan', 'media_player', 'cover', 'lock', 'climate')),
                    [],
                    f'{ref} must never fall back to a media player',
                )
        light = [{'entity_id': 'light.kitchen', 'attributes': {'friendly_name': 'Kitchen Light'}}]
        self.assertEqual(
            cli._match_entities(light, {'kind': 'device', 'ref': 'light'},
                                ('light', 'switch', 'fan', 'media_player')),
            ['light.kitchen'],
            'a light request still picks a light',
        )
        self.assertEqual(
            cli._match_entities(player, {'kind': 'device', 'ref': 'the tv'},
                                ('light', 'switch', 'media_player')),
            ['media_player.bedroom'],
            'a leading article must not bypass kind scoping',
        )
        for ref in ('socket', 'robot', 'bulb', 'ceiling light', 'AC', 'porte', 'door'):
            with self.subTest(ref=ref):
                self.assertEqual(
                    cli._match_entities(player, {'kind': 'device', 'ref': ref},
                                        ('light', 'switch', 'fan', 'media_player', 'cover', 'lock',
                                         'climate', 'vacuum')),
                    [],
                    f'{ref} must not match a media player by name across domains',
                )
        vacuum = [{'entity_id': 'vacuum.roborock', 'attributes': {'friendly_name': 'Roborock S7'}}]
        self.assertEqual(
            cli._match_entities(vacuum, {'kind': 'device', 'ref': 'robot'}, ('vacuum',)),
            ['vacuum.roborock'],
        )
        lock = [{'entity_id': 'lock.front_door', 'attributes': {'friendly_name': 'Front Door'}}]
        self.assertEqual(
            cli._match_entities(lock, {'kind': 'device', 'ref': 'porte'}, ('lock',)),
            ['lock.front_door'],
        )
        self.assertEqual(
            cli._match_entities(light, {'kind': 'device', 'ref': 'bulb'}, ('light',)),
            ['light.kitchen'],
        )
        self.assertEqual(
            cli._match_entities(light, {'kind': 'device', 'ref': 'ceiling light'}, ('light',)),
            ['light.kitchen'],
        )

    def test_category_and_domain_limits(self):
        self.assertEqual(len(self.m('light', ('light',), 'category')), 3)
        self.assertEqual(self.m('kitchen light', ('lock',)), [])     # never crosses domains

    def test_policy_still_refuses_garage(self):
        from src.adapters import home_assistant as HA
        self.assertEqual(HA.actions_for({'entity_id': 'cover.garage_door', 'attributes': {'device_class': 'garage'}}), {})


class TrainingDataMatchesRegistry(unittest.TestCase):
    def test_every_gold_reply_resolves(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'dev' / 'ai_training'))
        import home_families as H
        import make_dataset as V2
        train, test = H.build(V2.vary, k_train=2, k_test=1)
        rows = train + test
        self.assertGreater(len(rows), 300)
        for r in rows:
            g = r['reply']
            if g['skill_id']:
                S.resolve(g['skill_id'], g['params'])          # raises on unknown skill or bad params
                self.assertTrue(g['targets'])
            else:
                self.assertEqual(g['confidence'], 0.0)
        dialects = {r['dialect'] for r in rows}
        self.assertEqual(dialects, {'en-US', 'en-GB', 'fr'})

    def test_novel_rows_resolve(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'dev' / 'ai_training'))
        import home_families as H
        n = 0
        for dialect, text, exp in H.HOME_NOVEL:
            if exp[0] != 'skill':
                continue
            _, sid, params, ref = exp
            S.resolve(sid, params)               # raises on unknown skill or bad params
            self.assertTrue(ref)
            n += 1
        self.assertGreater(n, 20)


if __name__ == '__main__':
    unittest.main()
