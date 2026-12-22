# SPDX-License-Identifier: Apache-2.0
"""SONOFF Zigbee (via Zigbee2MQTT) adapter + ingest tests.

Real-hardware payloads come from the shipped emulators (byte-for-byte Z2M shapes);
the live W6 run is recorded separately in docs/evidence/sonoff-w6-21dec.md.
"""
import json
import unittest

from src.adapters.sonoff_zigbee_emulator import (
    S60ZbdPlugEmulator,
    Snzb02ldEmulator,
    Snzb04Emulator,
    Snzb06pEmulator,
)


class ParseTests(unittest.TestCase):
    def test_snzb02ld_temperature(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        out = parse_z2m_state(Snzb02ldEmulator(temperature=21.4, battery=95).mqtt_payloads()[Snzb02ldEmulator().topic], model='SNZB-02LD')
        self.assertEqual(out['values']['temperature'], 21.4)
        self.assertEqual(out['values']['battery'], 95)

    def test_snzb04_contact(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        emu = Snzb04Emulator(contact=True)
        emu.set_contact(True)  # battery end device stays silent until its first event
        out = parse_z2m_state(emu.mqtt_payloads()[emu.topic], model='SNZB-04P')
        self.assertIs(out['values']['contact'], True)

    def test_snzb06p_occupancy_and_no_private_leak(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        emu = Snzb06pEmulator(include_radar_debug=True)
        out = parse_z2m_state(emu.mqtt_payloads(include_radar_debug=True)[emu.topic], model='SNZB-06P')
        self.assertIs(out['values']['occupancy'], True)
        for private in ('ieee_address', 'mac', 'ip'):
            self.assertNotIn(private, out['values'])
        self.assertEqual(out['values']['radar_distance_cm'], 145)

    def test_plug_state_normalized(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        emu = S60ZbdPlugEmulator(state=True, power_w=42.0)
        out = parse_z2m_state(emu.mqtt_payloads()[emu.topic], model='S60ZB')
        self.assertEqual(out['values']['state'], 'on')
        self.assertEqual(out['values']['power'], 42.0)

    def test_malformed_payloads_refused(self):
        from src.adapters.sonoff_zigbee import SonoffError, parse_z2m_state

        for raw in (b'not json', b'[1,2]', b'{}', b'', None):
            with self.assertRaises(SonoffError):
                parse_z2m_state(raw)

    def test_illumination_identity_string_refused(self):
        from src.adapters.sonoff_zigbee import SonoffError, parse_z2m_state

        with self.assertRaises(SonoffError):
            parse_z2m_state({'illumination': '0x00124b0029a1b2c4', 'occupancy': True}, model='SNZB-06P')

    def test_out_of_range_values_refused(self):
        from src.adapters.sonoff_zigbee import SonoffError, parse_z2m_state

        for doc in ({'battery': 9999}, {'temperature': 1e308}, {'battery': -1}):
            with self.assertRaises(SonoffError):
                parse_z2m_state(doc)

    def test_plug_voltage_volts_normalised_to_mv(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        emu = S60ZbdPlugEmulator(state=True, power_w=10.0)
        out = parse_z2m_state(emu.mqtt_payloads()[emu.topic], model='S60ZB')
        self.assertEqual(out['values']['voltage'], emu.payload()['voltage'] * 1000)

    def test_private_keys_stripped_from_dict_input(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        out = parse_z2m_state({'contact': False, 'battery': 80, 'ieee_address': '0x1234', 'linkquality': 100})
        self.assertNotIn('ieee_address', out['values'])
        self.assertEqual(out['values']['linkquality'], 100)


class ControllerTests(unittest.TestCase):
    def test_sensor_facts_roundtrip(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee

        dev = SonoffZigbee(EmulatorTransport(Snzb04Emulator(contact=False, battery=88)), model='SNZB-04P')
        facts = {f['name']: f['value'] for f in dev.facts()}
        self.assertIs(facts['contact'], False)
        self.assertEqual(facts['battery'], 88)

    def test_sensor_write_refused_before_send(self):
        from src.adapters.sonoff_zigbee import (
            EmulatorTransport,
            SonoffBlocked,
            SonoffZigbee,
        )

        dev = SonoffZigbee(EmulatorTransport(Snzb04Emulator()), model='SNZB-04P', allow_writes=True)
        with self.assertRaises(SonoffBlocked):
            dev.set_reversible('state', 'on')

    def test_plug_readonly_by_default(self):
        from src.adapters.sonoff_zigbee import (
            EmulatorTransport,
            SonoffBlocked,
            SonoffZigbee,
        )

        dev = SonoffZigbee(EmulatorTransport(S60ZbdPlugEmulator(state=False)), model='S60ZB')
        with self.assertRaises(SonoffBlocked):
            dev.set_reversible('state', 'on')

    def test_plug_reversible_with_exact_undo(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee

        emu = S60ZbdPlugEmulator(state=False)
        dev = SonoffZigbee(EmulatorTransport(emu), model='S60ZB', allow_writes=True)
        result = dev.set_reversible('state', 'on')
        self.assertEqual(result['before'], 'off')
        self.assertEqual(result['after'], 'on')
        self.assertTrue(result['verified'])
        self.assertTrue(emu.state)
        undo = dev.undo('state')
        self.assertTrue(undo['exact'])
        self.assertFalse(emu.state)

    def test_wrapped_values_are_revalidated(self):
        from src.adapters.sonoff_zigbee import SonoffError, SonoffZigbee

        class WrappedTransport:
            def read(self):
                return {'values': {'contact': 'yes', 'battery': '95'}}

            def write(self, name, value):
                raise AssertionError('no write expected')

        dev = SonoffZigbee(WrappedTransport(), model='SNZB-04P')
        with self.assertRaises(SonoffError):
            dev.facts()

    def test_undo_gated_by_allow_writes(self):
        from src.adapters.sonoff_zigbee import (
            EmulatorTransport,
            SonoffBlocked,
            SonoffZigbee,
        )

        dev = SonoffZigbee(EmulatorTransport(S60ZbdPlugEmulator(state=False)), model='S60ZB', allow_writes=True)
        dev.set_reversible('state', 'on')
        dev.allow_writes = False
        with self.assertRaises(SonoffBlocked):
            dev.undo('state')

    def test_plug_invalid_value_refused(self):
        from src.adapters.sonoff_zigbee import (
            EmulatorTransport,
            SonoffBlocked,
            SonoffZigbee,
        )

        dev = SonoffZigbee(EmulatorTransport(S60ZbdPlugEmulator()), model='S60ZB', allow_writes=True)
        with self.assertRaises(SonoffBlocked):
            dev.set_reversible('state', 'dim')


class IngestHardeningTests(unittest.TestCase):
    def test_ieee_shaped_label_is_sanitised(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        emu = Snzb04Emulator(contact=True, ieee_address='0x00124b0029a1b2c4')
        dev = SonoffZigbee(EmulatorTransport(emu), model='SNZB-04P')
        reg = Registry()
        ingest_sonoff_z2m(reg, dev, b'\x42' * 32, emu.ieee_address, emu.ieee_address,
                          model='SNZB-04P', emulated=True)
        snap = reg.snapshot()
        self.assertNotIn('0x00124b0029a1b2c4', json.dumps(snap))
        self.assertEqual(snap['devices'][0]['label'], 'SONOFF Zigbee')

    def test_missing_ieee_refused(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        dev = SonoffZigbee(EmulatorTransport(Snzb04Emulator()), model='SNZB-04P')
        out = ingest_sonoff_z2m(Registry(), dev, b'\x42' * 32, '', 'door', model='SNZB-04P')
        self.assertEqual(out['status'], 'UNAVAILABLE')

    def test_writable_plug_category_is_switch(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        emu = S60ZbdPlugEmulator(state=True)
        dev = SonoffZigbee(EmulatorTransport(emu), model='S60ZB', allow_writes=True)
        reg = Registry()
        ingest_sonoff_z2m(reg, dev, b'\x42' * 32, emu.ieee_address, emu.friendly_name,
                          model='S60ZB', emulated=True)
        self.assertEqual(reg.snapshot()['devices'][0]['category'], 'switch')


class DiscoveryBranchTests(unittest.TestCase):
    def test_discovery_branch_ingests_supplied_sonoff_devices(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.discovery import run

        emu = Snzb06pEmulator(friendly_name='salon_presence', occupancy=True)
        entry = {
            'device': SonoffZigbee(EmulatorTransport(emu), model='SNZB-06P'),
            'ieee_address': emu.ieee_address,
            'friendly_name': emu.friendly_name,
            'model': 'SNZB-06P',
            'emulated': True,
        }
        snap, _reg = run({'sonoff_zigbee': [entry]}, b'\x42' * 32,
                         providers=('sonoff_zigbee',),
                         mdns_fn=lambda t: {'status': 'OK', 'packets': 0, 'instances': []})
        self.assertEqual(snap['providers']['sonoff_zigbee']['status'], 'OK')
        self.assertEqual(snap['providers']['sonoff_zigbee']['devices'], 1)
        self.assertIn('salon_presence', json.dumps(snap))

    def test_one_bad_entry_does_not_abort_discovery(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.discovery import run

        class ExplodingDevice:
            def facts(self):
                raise RuntimeError('boom')

        emu = Snzb06pEmulator(friendly_name='salon_presence', occupancy=True)
        good = {
            'device': SonoffZigbee(EmulatorTransport(emu), model='SNZB-06P'),
            'ieee_address': emu.ieee_address,
            'friendly_name': emu.friendly_name,
            'model': 'SNZB-06P',
            'emulated': True,
        }
        bad = {'device': ExplodingDevice(), 'ieee_address': '0x0000000000000001',
               'friendly_name': 'bad', 'model': 'SNZB-06P', 'emulated': True}
        snap, _reg = run({'sonoff_zigbee': [bad, good]}, b'\x42' * 32,
                         providers=('sonoff_zigbee',),
                         mdns_fn=lambda t: {'status': 'OK', 'packets': 0, 'instances': []})
        self.assertEqual(snap['providers']['sonoff_zigbee']['devices'], 1)
        self.assertEqual(snap['providers']['sonoff_zigbee']['unavailable'], 1)


class IngestTests(unittest.TestCase):
    def test_ingest_registers_sensor_without_raw_ieee(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        emu = Snzb04Emulator(contact=True, ieee_address='0x00124b0029a1b2c4')
        dev = SonoffZigbee(EmulatorTransport(emu), model='SNZB-04P')
        reg = Registry()
        out = ingest_sonoff_z2m(reg, dev, b'\x42' * 32, emu.ieee_address, emu.friendly_name,
                                model='SNZB-04P', emulated=True)
        self.assertEqual(out['status'], 'OK')
        snap = reg.snapshot()
        blob = json.dumps(snap)
        self.assertNotIn('0x00124b0029a1b2c4', blob)
        self.assertIn('snzb04_door', blob)  # friendly name is the public label
        self.assertIn('sonoff_status', blob)


class OracleFixTests(unittest.TestCase):
    """Regression tests for the 2026-12-21 independent oracle findings."""

    def test_mqtt_transport_plug_voltage_not_double_converted(self):
        from src.adapters.sonoff_zigbee import MqttTransport, SonoffZigbee

        class FakeMqtt:
            def __init__(self):
                self.state = {'state': 'OFF', 'voltage': 231.2, 'power': 12.0, 'energy': 3.5}

            def latest(self, topic):
                return json.dumps(self.state)

            def publish(self, topic, payload):
                self.state['state'] = json.loads(payload)['state']

        dev = SonoffZigbee(MqttTransport(FakeMqtt(), 'zigbee2mqtt/plug', model='S60ZB'),
                           model='S60ZB', allow_writes=True)
        facts = {f['name']: f['value'] for f in dev.facts()}
        self.assertEqual(facts['voltage'], 231200.0)
        result = dev.set_reversible('state', 'on')
        self.assertTrue(result['verified'])
        self.assertTrue(result['reversible'])

    def test_voltage_without_model_volts_normalised_battery_untouched(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        self.assertEqual(parse_z2m_state({'voltage': 231.2})['values']['voltage'], 231200.0)
        self.assertEqual(parse_z2m_state({'voltage': 3100})['values']['voltage'], 3100)
        # Idempotent: re-parsing already-converted values must not convert again
        # (this is what broke the MQTT plug path before 2026-12-21).
        once = parse_z2m_state({'voltage': 231.2})['values']
        self.assertEqual(parse_z2m_state(once)['values']['voltage'], 231200.0)

    def test_unhashable_values_refused_with_typed_errors(self):
        from src.adapters.sonoff_zigbee import (
            EmulatorTransport,
            SonoffBlocked,
            SonoffError,
            SonoffZigbee,
            parse_z2m_state,
        )

        with self.assertRaises(SonoffError):
            parse_z2m_state({'illumination': ['dark'], 'occupancy': True})
        dev = SonoffZigbee(EmulatorTransport(S60ZbdPlugEmulator()), model='S60ZB', allow_writes=True)
        with self.assertRaises(SonoffBlocked):
            dev.set_reversible(['state'], 'on')
        with self.assertRaises(SonoffBlocked):
            dev.set_reversible('state', ['on'])
        with self.assertRaises(SonoffBlocked):
            dev.undo(['state'])

    def test_readback_failure_keeps_undo_available(self):
        from src.adapters.sonoff_zigbee import SonoffError, SonoffZigbee

        class FlakyReadback:
            def __init__(self):
                self.state = 'off'
                self.reads = 0

            def read(self):
                self.reads += 1
                if self.reads == 2:
                    raise SonoffError('device went silent')
                return {'state': self.state, 'voltage': 230.0}

            def write(self, name, value):
                self.state = value

        dev = SonoffZigbee(FlakyReadback(), model='S60ZB', allow_writes=True)
        result = dev.set_reversible('state', 'on')
        self.assertFalse(result['verified'])
        self.assertFalse(result['reversible'])
        self.assertTrue(result['undo_available'])
        self.assertEqual(result['readback_error'], 'SonoffError')
        self.assertTrue(dev.undo('state')['exact'])

    def test_ingest_embedded_ieee_and_nonstring_name(self):
        from src.adapters.sonoff_zigbee import EmulatorTransport, SonoffZigbee
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        emu = Snzb04Emulator(contact=True, ieee_address='0x00124b0029a1b2c4')
        dev = SonoffZigbee(EmulatorTransport(emu), model='SNZB-04P')
        reg = Registry()
        out = ingest_sonoff_z2m(reg, dev, b'\x42' * 32, emu.ieee_address,
                                'kitchen 0x00124b0029a1b2c4', model='SNZB-04P', emulated=True)
        self.assertEqual(out['status'], 'OK')
        snap = reg.snapshot()
        self.assertNotIn('0x00124b0029a1b2c4', json.dumps(snap))
        self.assertEqual(snap['devices'][0]['label'], 'SONOFF Zigbee')
        out2 = ingest_sonoff_z2m(Registry(), dev, b'\x42' * 32, emu.ieee_address, 12345,
                                 model='SNZB-04P', emulated=True)
        self.assertEqual(out2['status'], 'OK')

    def test_ingest_malformed_facts_report_unavailable(self):
        from src.fabric.registry import Registry
        from src.fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m

        class BadFacts:
            def __init__(self, facts):
                self._facts = facts

            def facts(self):
                return self._facts

        for facts in ([{'name': 'contact'}], None, [None]):
            out = ingest_sonoff_z2m(Registry(), BadFacts(facts), b'\x42' * 32,
                                    '0x00124b0029a1b2c4', 'door')
            self.assertEqual(out['status'], 'UNAVAILABLE', facts)

    def test_discovery_non_iterable_supplied_does_not_abort(self):
        from src.fabric.discovery import run

        snap, _reg = run({'sonoff_zigbee': 123}, b'\x42' * 32,
                         providers=('sonoff_zigbee',),
                         mdns_fn=lambda t: {'status': 'OK', 'packets': 0, 'instances': []})
        self.assertEqual(snap['providers']['sonoff_zigbee']['unavailable'], 1)
        self.assertEqual(snap['providers']['sonoff_zigbee']['devices'], 0)

    def test_discovery_string_supplied_counts_one_unavailable(self):
        from src.fabric.discovery import run

        snap, _reg = run({'sonoff_zigbee': 'plug1'}, b'\x42' * 32,
                         providers=('sonoff_zigbee',),
                         mdns_fn=lambda t: {'status': 'OK', 'packets': 0, 'instances': []})
        self.assertEqual(snap['providers']['sonoff_zigbee']['unavailable'], 1)
        self.assertEqual(snap['providers']['sonoff_zigbee']['devices'], 0)

    def test_voltage_dispatch_by_model_preserves_sub_1000_mv_battery(self):
        from src.adapters.sonoff_zigbee import parse_z2m_state

        # Known sensor model: a 900 mV battery reading is NOT multiplied.
        self.assertEqual(
            parse_z2m_state({'voltage': 900}, model='SNZB-04P')['values']['voltage'], 900)
        # Known plug model: volts convert once, re-parse is idempotent.
        once = parse_z2m_state({'voltage': 231.2}, model='S60ZB')['values']
        self.assertEqual(parse_z2m_state(once, model='S60ZB')['values']['voltage'], 231200.0)
        # Unknown non-None model: sensor treatment, never guess volts.
        self.assertEqual(
            parse_z2m_state({'voltage': 231.2}, model='UNKNOWN-X')['values']['voltage'], 231.2)
        self.assertEqual(
            parse_z2m_state({'voltage': 900}, model='UNKNOWN-X')['values']['voltage'], 900)

    def test_private_keys_absent_from_parsed_values_exactly(self):
        # Tripwire for the defense-in-depth strip (mutation M2 is behaviourally
        # equivalent TODAY because READ excludes these keys): if READ is ever
        # widened to an identity key, this exact-equality fails unless the
        # explicit strip keeps it out.
        from src.adapters.sonoff_zigbee import parse_z2m_state

        out = parse_z2m_state({'contact': True, 'battery': 80,
                               'ieee_address': '0x00124b0029a1b2c4', 'mac': 'aa:bb:cc:dd:ee:ff',
                               'ip': '192.168.1.5', 'serialno': 'XYZ', 'serial': 'Z'})
        self.assertEqual(out['values'], {'contact': True, 'battery': 80})


if __name__ == '__main__':
    unittest.main()
