"""Audit tests: the per-domain action matrix, policy refusals, service-data validation and act/undo semantics.

SIMULATED: the Home Assistant side is ha_fake.FakeHA, an in-process loopback HTTP server.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ha_fake import FakeHA, TOKEN, default_states, entity  # noqa: E402

from src.adapters import home_assistant as HA  # noqa: E402


def bridge(url):
    return HA.HomeAssistant(url, TOKEN, poll_s=0.01, verify_s=0.1, windows={})


class DomainMatrix(unittest.TestCase):
    """One row per domain: what OpenBridge exposes, and why an action is withheld."""

    def acts(self, eid, state='on', **attrs):
        return sorted(HA.actions_for(entity(eid, state, **attrs)))

    def test_light_follows_supported_colour_modes(self):
        self.assertEqual(self.acts('light.a', supported_color_modes=['brightness']),
                         ['set_brightness', 'turn_off', 'turn_on'])
        self.assertEqual(self.acts('light.a', supported_color_modes=['color_temp']),
                         ['set_brightness', 'set_color_temp', 'turn_off', 'turn_on'])
        self.assertEqual(self.acts('light.a', supported_color_modes=['hs']),
                         ['set_brightness', 'set_color', 'turn_off', 'turn_on'])
        # An on/off-only light exposes no dimming action at all.
        self.assertEqual(self.acts('light.a', supported_color_modes=['onoff']), ['turn_off', 'turn_on'])
        # No supported_color_modes attribute: brightness is assumed, colour is not.
        self.assertEqual(self.acts('light.a'), ['set_brightness', 'turn_off', 'turn_on'])

    def test_every_other_domain(self):
        cases = {
            'switch.coffee': (['turn_off', 'turn_on'], {}),
            'fan.f': (['set_speed', 'turn_off', 'turn_on'], {'supported_features': 1}),
            'fan.f_no_speed': (['turn_off', 'turn_on'], {'supported_features': 0}),
            'climate.c': (['set_mode', 'set_temperature'], {'supported_features': 1,
                                                            'hvac_modes': ['off', 'heat']}),
            'climate.c_no_setpoint': (['set_mode'], {'supported_features': 2}),
            'media_player.tv': (['next', 'pause', 'play', 'previous', 'set_mute', 'set_volume',
                                 'turn_off', 'turn_on'], {'supported_features': 16829}),
            'media_player.speaker': (['turn_off', 'turn_on'], {'supported_features': 128 | 256}),
            'media_player.dumb': ([], {'supported_features': 0}),
            'cover.blinds': (['close', 'open', 'stop'], {'device_class': 'blind'}),
            'lock.door': (['lock'], {}),
            'vacuum.v': (['pause', 'return_to_base', 'start'], {'supported_features': 8192 | 4 | 16}),
            'vacuum.v_simple': ([], {'supported_features': 0}),
            'sensor.s': ([], {}),
            'binary_sensor.b': ([], {}),
            'alarm_control_panel.a': ([], {}),
        }
        for eid, (want, attrs) in cases.items():
            with self.subTest(entity=eid):
                self.assertEqual(self.acts(eid, **attrs), want)

    def test_sensitive_covers_have_no_action(self):
        for cls in ('garage', 'gate', 'door'):
            with self.subTest(device_class=cls):
                self.assertEqual(self.acts('cover.c', device_class=cls), [])

    def test_domains_outside_the_adapter_are_not_listed_at_all(self):
        for eid in ('scene.movie', 'script.goodnight', 'input_boolean.guest', 'button.press',
                    'number.level', 'select.mode', 'humidifier.h', 'valve.v', 'siren.s',
                    'lawn_mower.m', 'water_heater.w', 'text.t', 'update.u', 'weather.w',
                    'sun.sun', 'automation.a', 'timer.t', 'counter.c', 'group.g', 'event.e',
                    'todo.list', 'notify.n', 'tts.t', 'stt.s', 'conversation.c', 'zone.home'):
            with self.subTest(entity=eid):
                self.assertEqual(HA.actions_for(entity(eid, 'on')), {})
                self.assertNotIn(HA.domain_of(eid), HA.CATEGORY)

    def test_policy_refusals(self):
        self.assertEqual(HA.policy_refusal('lock', 'unlock'), 'OpenBridge never unlocks a door.')
        self.assertEqual(HA.policy_refusal('lock', 'open'), 'OpenBridge never opens a lock.')
        self.assertEqual(HA.policy_refusal('alarm_control_panel', 'arm_home'),
                         'Alarm systems are read-only in OpenBridge.')
        self.assertEqual(HA.policy_refusal('cover', 'open', entity('cover.g', 'closed', device_class='garage')),
                         'Garage doors and gates are never moved by OpenBridge.')
        self.assertIsNone(HA.policy_refusal('cover', 'open', entity('cover.b', 'closed', device_class='blind')))
        self.assertIsNone(HA.policy_refusal('light', 'turn_on'))
        self.assertIsNone(HA.policy_refusal('lock', 'lock'))

    def test_documented_missing_actions(self):
        # Capabilities Home Assistant exposes that this adapter does not carry (AUDIT findings).
        self.assertNotIn('set_position', HA.ALL_ACTIONS)          # cover position (0-100 %)
        self.assertNotIn('set_fan_mode', HA.ALL_ACTIONS)          # climate fan_mode / swing_mode
        self.assertNotIn('set_humidity', HA.ALL_ACTIONS)          # climate target humidity
        self.assertNotIn('select_source', HA.ALL_ACTIONS)         # media_player source
        self.assertNotIn('heat_cool', HA.HVAC_MODES)              # HA hvac mode 'heat_cool' refused
        self.assertNotIn('unlock', HA.ALL_ACTIONS)


class ExpectHelpers(unittest.TestCase):
    """The read-back predicates, including their defensive branches."""

    def test_colour_predicates_tolerate_bad_payloads(self):
        self.assertFalse(HA._expect_color({'state': 'on', 'attributes': {'hs_color': 'blue'}}, None, 10))
        self.assertFalse(HA._expect_color({'state': 'on', 'attributes': {'hs_color': ['x', 1]}}, None, 10))
        self.assertFalse(HA._expect_color({'state': 'off', 'attributes': {'hs_color': [10, 50]}}, None, 10))
        self.assertTrue(HA._expect_color({'state': 'on', 'attributes': {'hs_color': [6.0, 50]}}, None, 10))
        self.assertFalse(HA._expect_color({'state': 'on', 'attributes': {'hs_color': [5.0]}}, None, 10))
        self.assertFalse(HA._expect_color_temp({'state': 'on', 'attributes': {'color_temp_kelvin': 'x'}}, None, 2700))
        self.assertTrue(HA._expect_color_temp({'state': 'on', 'attributes': {'color_temp_kelvin': 2700}}, None, 2700))

    def test_numeric_predicates_tolerate_bad_payloads(self):
        self.assertFalse(HA._expect_speed({'attributes': {'percentage': 'fast'}}, None, 50))
        self.assertFalse(HA._expect_speed({'attributes': {}}, None, 50))
        self.assertTrue(HA._expect_speed({'attributes': {'percentage': 50}}, None, 51))
        self.assertFalse(HA._expect_volume({'attributes': {'volume_level': 'loud'}}, None, 50))
        self.assertFalse(HA._expect_volume({'attributes': {}}, None, 50))
        self.assertTrue(HA._expect_volume({'attributes': {'volume_level': 0.5}}, None, 50))
        self.assertFalse(HA._expect_brightness({'state': 'off', 'attributes': {'brightness': 128}}, None, 50))
        self.assertFalse(HA._expect_brightness({'state': 'on', 'attributes': {}}, None, 50))
        self.assertFalse(HA._expect_brightness({'state': 'on', 'attributes': {'brightness': True}}, None, 50))
        self.assertTrue(HA._expect_brightness({'state': 'on', 'attributes': {'brightness': 128}}, None, 50))
        self.assertFalse(HA._expect_temperature({'attributes': {}}, None, 20))
        self.assertFalse(HA._expect_temperature({'attributes': {'temperature': 'warm'}}, None, 20))
        self.assertTrue(HA._expect_temperature({'attributes': {'temperature': 20.0}}, None, 20))
        self.assertFalse(HA._expect_mute({'attributes': {'is_volume_muted': 'yes'}}, None, 1))
        self.assertFalse(HA._expect_mute({'attributes': {}}, None, 1))
        self.assertTrue(HA._expect_mute({'attributes': {'is_volume_muted': True}}, None, 1))


class ServiceData(unittest.TestCase):
    def setUp(self):
        self.ha = bridge('http://127.0.0.1:1')

    def data(self, action, value, state=None, eid='light.a', **attrs):
        st = state or entity(eid, 'on', **attrs)
        return self.ha._service_data(HA.domain_of(eid), action, value, st)

    def test_valid_values(self):
        self.assertEqual(self.data('set_brightness', 40), {'entity_id': 'light.a', 'brightness_pct': 40})
        self.assertEqual(self.data('set_volume', 30, eid='media_player.tv')['volume_level'], 0.3)
        self.assertEqual(self.data('set_temperature', 21.44, eid='climate.c')['temperature'], 21.4)
        self.assertEqual(self.data('set_color_temp', 2700)['color_temp_kelvin'], 2700)
        self.assertEqual(self.data('set_color', 359.6)['hs_color'], [0, 100])
        self.assertEqual(self.data('set_speed', 55, eid='fan.f')['percentage'], 55)
        self.assertEqual(self.data('set_mute', 1, eid='media_player.tv')['is_volume_muted'], True)
        self.assertEqual(self.data('set_mode', 'cool', eid='climate.c', hvac_modes=['heat', 'cool'])['hvac_mode'], 'cool')
        self.assertEqual(self.data('turn_on', None), {'entity_id': 'light.a'})

    def test_refused_values(self):
        cases = [('set_brightness', 0), ('set_brightness', 101), ('set_brightness', True), ('set_brightness', '50'),
                 ('set_volume', -1), ('set_volume', 101), ('set_speed', 101), ('set_speed', -1),
                 ('set_mute', 2), ('set_mute', 'yes'), ('set_color', 361), ('set_color', -1),
                 ('set_temperature', 6.9), ('set_temperature', 30.1), ('set_mode', 'heat_cool'),
                 ('set_mode', 'turbo'), ('turn_on', 5)]
        for action, value in cases:
            eid = {'set_volume': 'media_player.tv', 'set_mute': 'media_player.tv', 'set_speed': 'fan.f',
                   'set_temperature': 'climate.c', 'set_mode': 'climate.c'}.get(action, 'light.a')
            attrs = {'temperature': 19.0, 'min_temp': 7, 'max_temp': 30, 'hvac_modes': ['off', 'heat', 'cool']} \
                if eid == 'climate.c' else {}
            with self.subTest(action=action, value=value), self.assertRaises(HA.HABlocked):
                self.data(action, value, eid=eid, **attrs)

    def test_device_range_narrows_the_global_range(self):
        with self.assertRaises(HA.HABlocked):
            self.data('set_temperature', 25, eid='climate.c', temperature=19.0, min_temp=10, max_temp=22)
        self.assertEqual(self.data('set_temperature', 22, eid='climate.c', temperature=19.0,
                                   min_temp=10, max_temp=22)['temperature'], 22.0)
        with self.assertRaises(HA.HABlocked):
            self.data('set_color_temp', 2000, min_color_temp_kelvin=2200, max_color_temp_kelvin=6500)


class ActAndUndo(unittest.TestCase):
    def setUp(self):
        HA._sleep = lambda s: None
        self.fake = FakeHA().start()
        self.ha = bridge(self.fake.url)

    def tearDown(self):
        import time
        HA._sleep = time.sleep
        self.fake.stop()

    def test_brightness_verified_and_undone_exactly(self):
        r = self.ha.act('light.ceiling', 'set_brightness', 40)
        self.assertEqual((r['before'], r['after'], r['verified'], r['reversible']), ('on', 'on', True, True))
        self.assertAlmostEqual(self.fake.state_of('light.ceiling')['attributes']['brightness'], 102, delta=3)
        self.assertEqual(self.ha.undo('light.ceiling')['exact'], True)
        self.assertEqual(self.fake.state_of('light.ceiling')['attributes']['brightness'], 128)

    def test_colour_temperature_and_hue(self):
        self.assertTrue(self.ha.act('light.desk', 'set_color_temp', 4000)['verified'])
        self.assertTrue(self.ha.undo('light.desk')['exact'])
        self.assertEqual(self.fake.state_of('light.desk')['attributes']['color_temp_kelvin'], 2700)
        self.assertTrue(self.ha.act('light.strip', 'set_color', 10)['verified'])
        self.assertTrue(self.ha.undo('light.strip')['exact'])
        self.assertEqual(self.fake.state_of('light.strip')['attributes']['hs_color'], [240.0, 80.0])

    def test_undo_of_a_light_that_was_off(self):
        self.fake.states['light.ceiling']['state'] = 'off'
        self.fake.states['light.ceiling']['attributes']['brightness'] = None
        self.assertTrue(self.ha.act('light.ceiling', 'turn_on')['verified'])
        self.assertEqual(self.ha.undo('light.ceiling')['exact'], True)
        self.assertEqual(self.fake.state_of('light.ceiling')['state'], 'off')

    def test_undo_of_a_light_reported_without_brightness(self):
        self.fake.states['light.desk']['attributes'].pop('brightness', None)
        self.assertTrue(self.ha.act('light.desk', 'set_color_temp', 5000)['verified'])
        self.assertEqual(self.ha.undo('light.desk')['exact'], True)
        domain, service, data = self.fake.services_called()[-1]
        self.assertEqual((domain, service), ('light', 'turn_on'))
        self.assertNotIn('brightness_pct', data)      # no brightness was known, so none is restored
        self.assertEqual(data, {'entity_id': 'light.desk', 'color_temp_kelvin': 2700})

    def test_switch_on_off_undo(self):
        self.assertTrue(self.ha.act('switch.coffee', 'turn_on')['verified'])
        self.assertEqual(self.fake.state_of('switch.coffee')['state'], 'on')
        self.assertTrue(self.ha.undo('switch.coffee')['exact'])
        self.assertEqual(self.fake.state_of('switch.coffee')['state'], 'off')

    def test_media_player_volume_mute_play_pause(self):
        self.assertTrue(self.ha.act('media_player.tv', 'set_volume', 55)['verified'])
        self.assertEqual(self.ha.undo('media_player.tv')['exact'], True)
        self.assertAlmostEqual(self.fake.state_of('media_player.tv')['attributes']['volume_level'], 0.2)
        self.assertTrue(self.ha.act('media_player.tv', 'set_mute', 1)['verified'])
        self.assertEqual(self.ha.undo('media_player.tv')['exact'], True)
        self.assertFalse(self.fake.state_of('media_player.tv')['attributes']['is_volume_muted'])
        self.assertTrue(self.ha.act('media_player.tv', 'pause')['verified'])
        self.assertTrue(self.ha.act('media_player.tv', 'next')['verified'])
        self.assertTrue(self.ha.act('media_player.tv', 'previous')['verified'])

    def test_media_player_undo_to_playing_restarts_playback(self):
        self.assertTrue(self.ha.act('media_player.tv', 'turn_off')['verified'])
        self.assertEqual(self.fake.state_of('media_player.tv')['state'], 'off')
        self.assertEqual(self.ha.undo('media_player.tv')['exact'], True)
        self.assertEqual(self.fake.state_of('media_player.tv')['state'], 'playing')

    def test_media_player_undo_without_the_play_feature_bit(self):
        # The entity does not advertise PLAY, so the Undo only turns the player back on and trusts its state.
        self.fake.states['media_player.tv']['attributes']['supported_features'] = 128 | 256
        self.fake.TARGET[('media_player', 'turn_on')] = 'playing'
        try:
            self.assertTrue(self.ha.act('media_player.tv', 'turn_off')['verified'])
            self.assertEqual(self.ha.undo('media_player.tv')['exact'], True)
        finally:
            self.fake.TARGET[('media_player', 'turn_on')] = 'idle'
        self.assertEqual([c[1] for c in self.fake.services_called()], ['turn_off', 'turn_on'])

    def test_media_player_undo_to_standby(self):
        self.fake.states['media_player.tv']['state'] = 'standby'
        self.assertTrue(self.ha.act('media_player.tv', 'turn_on')['verified'])
        self.assertEqual(self.ha.undo('media_player.tv')['exact'], True)
        self.assertEqual(self.fake.services_called()[-1][1], 'turn_off')

    def test_turn_off_verified_false_when_the_device_reports_standby(self):
        # Android TV / many media players report 'standby', never 'off': EXPECT['turn_off'] misses it.
        self.fake.states['media_player.tv']['state'] = 'playing'
        self.fake.TARGET[('media_player', 'turn_off')] = 'standby'
        try:
            r = self.ha.act('media_player.tv', 'turn_off')
        finally:
            self.fake.TARGET[('media_player', 'turn_off')] = 'off'
        self.assertEqual((r['after'], r['verified']), ('standby', False))
        self.assertTrue(r['reversible'])                 # reported reversible although nothing was recorded
        with self.assertRaises(HA.HABlocked):            # no Undo recorded for an unverified action
            self.ha.undo('media_player.tv')

    def test_climate_temperature_and_mode_undo(self):
        self.assertTrue(self.ha.act('climate.hall', 'set_temperature', 21)['verified'])
        self.assertEqual(self.ha.undo('climate.hall')['exact'], True)
        self.assertEqual(self.fake.state_of('climate.hall')['attributes']['temperature'], 19.0)
        self.assertTrue(self.ha.act('climate.hall', 'set_mode', 'cool')['verified'])
        self.assertEqual(self.ha.undo('climate.hall')['exact'], True)
        self.assertEqual(self.fake.state_of('climate.hall')['state'], 'heat')

    def test_fan_speed_undo(self):
        self.assertTrue(self.ha.act('fan.ceiling', 'set_speed', 80)['verified'])
        self.assertEqual(self.ha.undo('fan.ceiling')['exact'], True)
        self.assertEqual(self.fake.state_of('fan.ceiling')['attributes']['percentage'], 50)

    def test_cover_lock_vacuum_are_momentary_and_unreversible(self):
        r = self.ha.act('cover.blinds', 'open')
        self.assertEqual((r['verified'], r['reversible'], r['after']), (True, False, 'open'))
        r = self.ha.act('lock.front_door', 'lock')
        self.assertEqual((r['verified'], r['reversible']), (True, False))
        r = self.ha.act('vacuum.robot', 'start')
        self.assertEqual((r['verified'], r['reversible']), (True, False))
        r = self.ha.act('vacuum.robot', 'return_to_base')
        self.assertEqual((r['after'], r['verified']), ('returning', True))

    def test_a_cover_still_moving_is_executed_not_verified(self):
        self.fake.intermediate[('cover', 'open_cover')] = 'opening'
        r = self.ha.act('cover.blinds', 'open')
        self.assertEqual((r['after'], r['verified']), ('opening', None))

    def test_stop_on_an_idle_cover_verifies_without_any_change(self):
        # EXPECT['stop'] accepts 'open'/'closed', so a device that does not move at all still reads back
        # as verified: the report proves nothing about the stop (AUDIT finding M-04).
        self.fake.ignore_calls = True
        r = self.ha.act('cover.blinds', 'stop')
        self.assertEqual((r['before'], r['after'], r['verified']), ('closed', 'closed', True))
        self.assertEqual(self.fake.services_called()[0][:2], ('cover', 'stop_cover'))
        # Same shape for a lock that is already locked and a player that is already playing.
        self.fake.states['lock.front_door']['state'] = 'locked'
        self.assertEqual(self.ha.act('lock.front_door', 'lock')['verified'], True)
        self.fake.states['media_player.tv']['state'] = 'playing'
        self.assertEqual(self.ha.act('media_player.tv', 'next')['verified'], True)

    def test_unavailable_entity_is_refused(self):
        self.fake.states['switch.coffee']['state'] = 'unavailable'
        with self.assertRaises(HA.HABlocked) as ctx:
            self.ha.act('switch.coffee', 'turn_on')
        self.assertIn('unavailable', str(ctx.exception))
        self.assertEqual(self.fake.services_called(), [])

    def test_second_change_is_refused_until_undo(self):
        self.assertTrue(self.ha.act('switch.coffee', 'turn_on')['verified'])
        with self.assertRaises(HA.HABlocked) as ctx:
            self.ha.act('switch.coffee', 'turn_off')
        self.assertIn('pending Undo', str(ctx.exception))
        self.ha.undo('switch.coffee')
        self.assertTrue(self.ha.act('switch.coffee', 'turn_on')['verified'])

    def test_undo_without_a_recorded_change(self):
        with self.assertRaises(HA.HABlocked):
            self.ha.undo('switch.coffee')

    def test_unknown_and_foreign_actions_are_refused(self):
        with self.assertRaises(HA.HABlocked):
            self.ha.act('light.ceiling', 'explode')
        with self.assertRaises(HA.HABlocked):
            self.ha.act('alarm_control_panel.home', 'disarm')
        with self.assertRaises(HA.HABlocked):
            self.ha.act('lock.front_door', 'unlock')
        with self.assertRaises(HA.HABlocked):
            self.ha.act('cover.garage', 'open')
        self.assertEqual(self.fake.services_called(), [])

    def test_confirm(self):
        self.fake.states['switch.coffee']['state'] = 'on'
        self.assertTrue(self.ha.confirm('switch.coffee', 'turn_on')['verified'])
        self.assertFalse(self.ha.confirm('switch.coffee', 'turn_off')['verified'])
        with self.assertRaises(HA.HABlocked):
            self.ha.confirm('switch.coffee', 'teleport')

    def test_light_look_and_comparison(self):
        self.assertEqual(HA.HomeAssistant._light_look(entity('light.a', 'off', brightness=5)), {'state': 'off'})
        self.assertEqual(HA.HomeAssistant._light_look(entity('light.a', 'on', brightness='x')), {'state': 'on'})
        self.assertEqual(HA.HomeAssistant._light_look(
            entity('light.a', 'on', brightness=255, color_mode='xy', hs_color=[10, 20])),
            {'state': 'on', 'pct': 100, 'hs': [10.0, 20.0]})
        look = {'state': 'on', 'pct': 50, 'kelvin': 2700}
        self.assertFalse(HA.HomeAssistant._same_light(look, entity('light.a', 'off', brightness=128)))
        self.assertFalse(HA.HomeAssistant._same_light(look, entity('light.a', 'on', brightness=128, color_temp_kelvin=4000)))
        self.assertTrue(HA.HomeAssistant._same_light(
            look, entity('light.a', 'on', brightness=130, color_mode='color_temp', color_temp_kelvin=2750)))
        hs = {'state': 'on', 'hs': [240.0, 80.0]}
        self.assertFalse(HA.HomeAssistant._same_light(hs, entity('light.a', 'on', hs_color=[10.0, 80.0])))
        self.assertFalse(HA.HomeAssistant._same_light(hs, entity('light.a', 'on', hs_color=[240.0, 50.0])))
        self.assertFalse(HA.HomeAssistant._same_light(hs, entity('light.a', 'on')))
        self.assertTrue(HA.HomeAssistant._same_light(
            hs, entity('light.a', 'on', color_mode='hs', hs_color=[241.0, 80.0])))


if __name__ == '__main__':
    unittest.main()
