"""SNZB-04 door sensor and S60 Zigbee plug emulators: payloads, boot silence, and power-on behavior."""
import json
import unittest

from src.adapters import mqtt as M
from src.adapters.sonoff_zigbee_emulator import (
    S60ZbdPlugEmulator,
    Snzb02ldEmulator,
    Snzb04Emulator,
    Snzb06pEmulator,
)
from tests.fabric.test_mqtt_z2m_sensors import _LocalZ2mBroker as LoopbackBroker


class Snzb04PayloadTests(unittest.TestCase):
    def test_payload_exact_shapes(self):
        door = Snzb04Emulator(friendly_name='snzb04_door', contact=True, battery=91,
                              voltage=2985, linkquality=137)
        self.assertEqual(door.topic, 'zigbee2mqtt/snzb04_door')
        self.assertEqual(door.payload(), {
            'contact': True, 'battery': 91, 'voltage': 2985, 'linkquality': 137,
        })
        self.assertIs(door.payload()['contact'], True)
        self.assertEqual(door.payload(include_private=True), {
            'contact': True, 'battery': 91, 'voltage': 2985, 'linkquality': 137,
            'ieee_address': '0x00124b0029a1b2c4',
        })

        awake = Snzb04Emulator(friendly_name='snzb04_door', contact=False, battery=91,
                               voltage=2985, linkquality=137, boot_unknown=False)
        payloads = awake.mqtt_payloads()
        self.assertEqual(list(payloads), ['zigbee2mqtt/snzb04_door'])
        self.assertEqual(json.loads(payloads['zigbee2mqtt/snzb04_door']), {
            'contact': False, 'battery': 91, 'voltage': 2985, 'linkquality': 137,
        })
        self.assertEqual(awake.device_entry(), {
            'friendly_name': 'snzb04_door',
            'ieee_address': '0x00124b0029a1b2c4',
            'type': 'EndDevice',
            'model_id': 'SNZB-04',
            'manufacturer': 'SONOFF',
            'supported': True,
        })

    def test_availability_payload_and_validation(self):
        door = Snzb04Emulator(friendly_name='snzb04_door')
        self.assertEqual(door.availability_payload('online'),
                         {'zigbee2mqtt/snzb04_door/availability': b'online'})
        self.assertEqual(door.availability_payload('offline'),
                         {'zigbee2mqtt/snzb04_door/availability': b'offline'})
        self.assertEqual(door.availability_payload(),
                         {'zigbee2mqtt/snzb04_door/availability': b'online'})
        for bad in ('dead', '', None, 1):
            with self.subTest(state=bad), self.assertRaises(ValueError):
                door.availability_payload(bad)
        # The shared _availability helper keeps the sister emulators validating identically.
        for emu in (Snzb02ldEmulator(), Snzb06pEmulator()):
            with self.subTest(emulator=type(emu).__name__), self.assertRaises(ValueError):
                emu.availability_payload('dead')


class Snzb04BootUnknownTests(unittest.TestCase):
    def test_boot_unknown_silent_until_set_contact(self):
        door = Snzb04Emulator(friendly_name='snzb04_door', contact=False, battery=88,
                              voltage=2990, linkquality=130)
        self.assertTrue(door.boot_unknown)
        # payload() still reports the current state while nothing is published.
        self.assertEqual(door.payload(), {
            'contact': False, 'battery': 88, 'voltage': 2990, 'linkquality': 130,
        })
        self.assertEqual(door.mqtt_payloads(), {})

        self.assertIs(door.set_contact(True), True)
        self.assertFalse(door.boot_unknown)
        payloads = door.mqtt_payloads()
        self.assertEqual(list(payloads), ['zigbee2mqtt/snzb04_door'])
        self.assertEqual(json.loads(payloads['zigbee2mqtt/snzb04_door']), {
            'contact': True, 'battery': 88, 'voltage': 2990, 'linkquality': 130,
        })

    def test_toggle_lifts_boot_unknown_and_flips_contact(self):
        door = Snzb04Emulator(friendly_name='snzb04_door', contact=False)
        self.assertEqual(door.mqtt_payloads(), {})
        self.assertIs(door.toggle(), True)
        self.assertFalse(door.boot_unknown)
        self.assertIs(json.loads(door.mqtt_payloads()['zigbee2mqtt/snzb04_door'])['contact'], True)
        self.assertIs(door.toggle(), False)
        self.assertIs(json.loads(door.mqtt_payloads()['zigbee2mqtt/snzb04_door'])['contact'], False)

    def test_boot_unknown_delivery_over_loopback_broker(self):
        door = Snzb04Emulator(friendly_name='snzb04_door', contact=False, battery=88,
                              voltage=2990, linkquality=130)
        # Before any contact event the sleeping battery device has published nothing retained.
        broker = LoopbackBroker(retained=door.mqtt_payloads())
        client = M.Client('127.0.0.1', broker.port)
        try:
            client.connect()
            found = M.discover(client, seconds=0.6)
            self.assertNotIn('zigbee2mqtt/snzb04_door', client.cache)
            self.assertIsNone(client.cached('zigbee2mqtt/snzb04_door'))
            self.assertTrue(all(d['label'] != 'snzb04_door' for d in found))
        finally:
            client.close()
            broker.close()

        door.set_contact(True)
        # A fresh broker carrying only the post-event payloads delivers the contact state.
        broker = LoopbackBroker(retained=door.mqtt_payloads())
        client = M.Client('127.0.0.1', broker.port)
        try:
            client.connect()
            M.discover(client, seconds=0.6)
            self.assertIn('zigbee2mqtt/snzb04_door', client.cache)
            self.assertEqual(json.loads(client.cached('zigbee2mqtt/snzb04_door')), {
                'contact': True, 'battery': 88, 'voltage': 2990, 'linkquality': 130,
            })
        finally:
            client.close()
            broker.close()


class S60PlugPayloadTests(unittest.TestCase):
    def test_payload_exact_shapes_on_and_off(self):
        plug = S60ZbdPlugEmulator(friendly_name='s60_plug', state=False, power_w=115.0,
                                  voltage_v=230.0, linkquality=150)
        self.assertEqual(plug.topic, 'zigbee2mqtt/s60_plug')
        self.assertEqual(plug.payload(), {
            'state': 'OFF', 'power': 0.0, 'voltage': 230.0, 'current': 0.0, 'linkquality': 150,
        })

        plug.set_state(True)
        self.assertEqual(plug.payload(), {
            'state': 'ON', 'power': 115.0, 'voltage': 230.0, 'current': 0.5, 'linkquality': 150,
        })
        payloads = plug.mqtt_payloads()
        self.assertEqual(list(payloads), ['zigbee2mqtt/s60_plug'])
        self.assertEqual(json.loads(payloads['zigbee2mqtt/s60_plug']), plug.payload())
        self.assertEqual(plug.device_entry(), {
            'friendly_name': 's60_plug',
            'ieee_address': '0x00124b0029e56060',
            'type': 'Router',
            'model_id': 'S60ZB',
            'manufacturer': 'SONOFF',
            'supported': True,
        })

    def test_defaults(self):
        plug = S60ZbdPlugEmulator()
        self.assertEqual(plug.friendly_name, 's60_plug')
        self.assertIs(plug.state, False)
        self.assertEqual(plug.power_w, 0.0)
        self.assertEqual(plug.voltage_v, 230.0)
        self.assertEqual(plug.payload(), {
            'state': 'OFF', 'power': 0.0, 'voltage': 230.0, 'current': 0.0,
            'linkquality': plug.linkquality,
        })

    def test_power_on_behavior_validation(self):
        for good in ('off', 'on', 'previous'):
            with self.subTest(power_on_behavior=good):
                self.assertEqual(S60ZbdPlugEmulator(power_on_behavior=good).power_on_behavior, good)
        for bad in ('bogus', '', 'ON', None):
            with self.subTest(power_on_behavior=bad), self.assertRaises(ValueError):
                S60ZbdPlugEmulator(power_on_behavior=bad)

    def test_availability_payload_and_validation(self):
        plug = S60ZbdPlugEmulator(friendly_name='s60_plug')
        self.assertEqual(plug.availability_payload('online'),
                         {'zigbee2mqtt/s60_plug/availability': b'online'})
        self.assertEqual(plug.availability_payload('offline'),
                         {'zigbee2mqtt/s60_plug/availability': b'offline'})
        for bad in ('dead', '', None, 1):
            with self.subTest(state=bad), self.assertRaises(ValueError):
                plug.availability_payload(bad)


class S60PlugPowerCycleTests(unittest.TestCase):
    def test_power_cycle_matrix(self):
        cases = [
            ('off', True, False), ('off', False, False),
            ('on', True, True), ('on', False, True),
            ('previous', True, True), ('previous', False, False),
        ]
        for behavior, initial, expected in cases:
            with self.subTest(power_on_behavior=behavior, initial=initial):
                plug = S60ZbdPlugEmulator(friendly_name='s60_plug', state=initial,
                                          power_w=115.0, voltage_v=230.0,
                                          power_on_behavior=behavior)
                self.assertIs(plug.power_cycle(), expected)
                self.assertIs(plug.state, expected)
                self.assertEqual(plug.payload()['state'], 'ON' if expected else 'OFF')
                if expected:
                    self.assertEqual(plug.payload()['power'], 115.0)
                    self.assertEqual(plug.payload()['current'], 0.5)
                else:
                    self.assertEqual(plug.payload()['power'], 0.0)
                    self.assertEqual(plug.payload()['current'], 0.0)


if __name__ == '__main__':
    unittest.main()
