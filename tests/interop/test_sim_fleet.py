"""Sim fleet: 100 devices through the real adapters + fabric ingests + routes."""
import unittest

from tests.interop.sim_companion import FleetServer


class FleetCounts(unittest.TestCase):
    def test_100_devices_ingested(self):
        with FleetServer() as fs:
            self.assertEqual(fs.ha_report['status'], 'OK')
            self.assertEqual(fs.ha_report['devices'], 79)
            self.assertEqual(fs.mqtt_report['status'], 'OK')
            self.assertEqual(fs.mqtt_report['devices'], 20)
            self.assertEqual(fs.tuya_report['status'], 'OK')
            devs = fs.snapshot['devices']
            self.assertEqual(len([d for d in devs if d['category'] != 'hub']), 100)
            cats = {}
            for d in devs:
                cats[d['category']] = cats.get(d['category'], 0) + 1
            for cat, n in (('light', 23), ('plug', 24), ('fan', 6),
                           ('thermostat', 6), ('media_player', 8), ('cover', 8),
                           ('lock', 4), ('robot', 4), ('sensor', 12),
                           ('alarm', 4), ('vacuum', 1)):
                self.assertEqual(cats.get(cat), n, cat)


class HomeAssistantMatrix(unittest.TestCase):
    ROWS = [
        ('light.sim_light_00', 'turn_on', None, True),
        ('light.sim_light_01', 'set_brightness', 60, True),
        ('light.sim_light_02', 'set_color_temp', 4000, True),
        ('light.sim_light_03', 'set_color', 120, True),
        ('switch.sim_plug_00', 'turn_on', None, True),
        ('fan.sim_fan_00', 'set_speed', 40, True),
        ('climate.sim_thermostat_00', 'set_temperature', 21, True),
        ('climate.sim_thermostat_01', 'set_mode', 'cool', True),
        ('media_player.sim_speaker_00', 'set_volume', 30, True),
        ('media_player.sim_speaker_01', 'play', None, False),
        ('cover.sim_blind_01', 'close', None, False),
        ('lock.sim_lock_01', 'lock', None, False),
        ('vacuum.sim_robot_00', 'start', None, False),
    ]

    def test_act_then_exact_undo(self):
        with FleetServer() as fs:
            for eid, action, value, reversible in self.ROWS:
                with self.subTest(eid=eid, action=action):
                    r = fs.fleet.ha.act(eid, action, value)
                    self.assertTrue(r['verified'], r)
                    self.assertEqual(r['reversible'], reversible)
                    if reversible:
                        u = fs.fleet.ha.undo(eid)
                        self.assertTrue(u['exact'], u)

    def test_policy_refusals_change_nothing(self):
        from src.adapters.home_assistant import HABlocked
        with FleetServer() as fs:
            ha = fs.fleet.ha
            before = {e['entity_id']: (e['state'], dict(e['attributes']))
                      for e in ha.states()}
            for eid, action in (('lock.sim_lock_00', 'unlock'),
                                ('lock.sim_lock_00', 'open'),
                                ('cover.sim_garage_door', 'open'),
                                ('cover.sim_garden_gate', 'close'),
                                ('alarm_control_panel.sim_alarm_00', 'turn_on'),
                                ('sensor.sim_sensor_00', 'turn_on')):
                with self.subTest(eid=eid, action=action):
                    with self.assertRaises(HABlocked):
                        ha.act(eid, action)
            after = {e['entity_id']: (e['state'], dict(e['attributes']))
                     for e in ha.states()}
            self.assertEqual(before, after)
            from src.adapters.home_assistant import policy_refusal
            self.assertTrue(policy_refusal(
                'cover', 'open', {'attributes': {'device_class': 'door'}}))
            self.assertIsNone(policy_refusal(
                'cover', 'open', {'attributes': {'device_class': 'blind'}}))


class MqttMatrix(unittest.TestCase):
    def test_families_act_and_undo(self):
        from src.adapters import mqtt as M
        with FleetServer() as fs:
            descs = {}
            for d in fs.fleet.mqtt_descriptors:
                descs.setdefault(d['family'], d)
            self.assertEqual(sorted(descs), ['shelly', 'tasmota', 'z2m'])
            dev = M.open_device(fs.fleet.mqtt, descs['tasmota'])
            self.assertTrue(dev.set_reversible('power', 'on')['verified'])
            self.assertTrue(dev.undo('power')['exact'])
            self.assertTrue(dev.set_reversible('brightness', 70)['verified'])
            self.assertTrue(dev.undo('brightness')['exact'])
            self.assertIsNone(dev.command('toggle')['verified'])
            dev = M.open_device(fs.fleet.mqtt, descs['shelly'])
            self.assertTrue(dev.set_reversible('power', 'on')['verified'])
            self.assertIn('watts', {f['name'] for f in dev.facts()})
            self.assertTrue(dev.undo('power')['exact'])
            dev = M.open_device(fs.fleet.mqtt, descs['z2m'])
            self.assertTrue(dev.set_reversible('power', 'on')['verified'])
            self.assertTrue(dev.undo('power')['exact'])
            self.assertTrue(dev.set_reversible('brightness', 50)['verified'])
            self.assertTrue(dev.undo('brightness')['exact'])

    def test_mqtt_policy(self):
        from src.adapters import mqtt as M
        with FleetServer() as fs:
            dev = M.open_device(fs.fleet.mqtt, fs.fleet.mqtt_descriptors[0])
            with self.assertRaises(M.MqttBlocked):
                dev.set_reversible('firmware', 'x')
            with self.assertRaises(M.MqttBlocked):
                dev.command('reset')


class TuyaMatrix(unittest.TestCase):
    def test_settings_and_commands(self):
        from src.adapters import tuya_local as T
        with FleetServer() as fs:
            vac = fs.fleet.tuyas[0]
            r = vac.set_reversible('suction', 'strong')
            self.assertTrue(r['verified'], r)
            self.assertTrue(vac.undo('suction')['exact'])
            self.assertTrue(T.command(vac, 'start')['verified'])
            self.assertTrue(T.command(vac, 'dock')['verified'])
            mv = T.command(vac, 'move', 'forward', move_s=0.2)
            self.assertTrue(mv['auto_stopped'])
            self.assertIsNone(mv['verified'])
            with self.assertRaises(T.TuyaBlocked):
                T.command(vac, 'nope')
            with self.assertRaises(T.TuyaBlocked):
                T.refuse_dp(2)


class FabricLinks(unittest.TestCase):
    def test_control_links_and_caps(self):
        with FleetServer() as fs:
            links = {(l['parent'], l['child']): l['grants']
                     for l in fs.snapshot['links']}
            for d in fs.snapshot['devices']:
                key = d['key']
                caps = {(c['name'], c['level'], c['status']) for c in d['capabilities']}
                grants = links.get(('pc', key), [])
                if ('ha_control', 'write', 'IMPLEMENTED_UNVERIFIED') in caps \
                        or ('mqtt_control', 'write', 'IMPLEMENTED_UNVERIFIED') in caps:
                    self.assertIn('control', grants, key)
                if d['category'] in ('sensor', 'alarm'):
                    self.assertNotIn('control', grants, key)
            blocked = [d['key'] for d in fs.snapshot['devices']
                       if ('ha_control', 'write', 'BLOCKED') in
                       {(c['name'], c['level'], c['status']) for c in d['capabilities']}]
            self.assertTrue(any('garage' in fs.registry.devices[k].get('ha_entity', '')
                                for k in blocked))
            self.assertEqual(len(blocked), 2 + 4)  # garage + gate + 4 alarms


class SnapshotPrivacy(unittest.TestCase):
    def test_snapshot_holds_no_secrets_or_raw_ids(self):
        import json
        with FleetServer() as fs:
            blob = json.dumps(fs.snapshot)
            self.assertNotIn('sim-fleet-token', blob)
            self.assertNotIn('local_key', blob)
            self.assertNotIn('0000000000000000', blob)
            self.assertNotIn('sim-tuya-', blob)
            self.assertNotIn('127.0.0.1', blob)
            # Topic paths (routable) stay off; bare id fragments survive only
            # inside human labels (device names), like HA friendly names.
            for token in ('tele/', 'stat/', 'cmnd/', 'shellies/', 'zigbee2mqtt/'):
                self.assertNotIn(token, blob)
            for eid in ('light.sim_light_00', 'switch.sim_plug_00',
                        'climate.sim_thermostat_00'):
                self.assertNotIn(eid, blob)


class RoutesReady(unittest.TestCase):
    def test_home_routes_ready_where_controllable(self):
        from src.runtime.routing import Router
        with FleetServer() as fs:
            rt = Router(fs.server)
            ready, blocked, other = 0, [], []
            for d in fs.snapshot['devices']:
                if d['category'] in ('hub', 'sensor', 'alarm', 'vacuum'):
                    continue
                caps = {(c['name'], c['level'], c['status']) for c in d['capabilities']}
                doc = rt.skill_routes('home_set', d['key'])
                doc2 = rt.skill_routes('home_command', d['key'])
                if doc['selected_route_id'] or doc2['selected_route_id']:
                    ready += 1
                    self.assertNotIn(('ha_control', 'write', 'BLOCKED'), caps, d['key'])
                elif ('ha_control', 'write', 'BLOCKED') in caps:
                    blocked.append(d['key'])
                    reasons = {r['reason'] for r in doc['routes'] + doc2['routes']
                               if r['reason']}
                    self.assertEqual(reasons, {'policy_blocked'}, d['key'])
                else:
                    other.append(d['key'])
            # 79 ha + 20 mqtt minus 2 policy-blocked covers = 97... minus the
            # 12 sensors + 4 alarms skipped above: 81 READY, 2 BLOCKED
            self.assertEqual(ready, 81, other[:5])
            self.assertEqual(other, [])
            self.assertEqual(len(blocked), 2)


if __name__ == '__main__':
    unittest.main()
