# SPDX-License-Identifier: Apache-2.0
"""Tests for Heltec WiFi LoRa 32 V4R8 OpenBridge adapter, emulator, and v5 sealed wire protocol."""
import json
import time
import unittest

from src.adapters.heltec_lora import (
    HeltecLora,
    HeltecLoraBlocked,
    HeltecLoraBridge,
    HeltecLoraTransport,
    SYNC_MODE_WORDS,
    build_meshtastic_header,
    parse_meshtastic_header,
)
from src.adapters.heltec_lora_emulator import HeltecLoraEmulator, HeltecLoraWireEmulator
from src.adapters.windows_bridge import BridgeUnavailable
from src.fabric.heltec_lora_ingest import ingest_heltec_lora
from src.fabric.registry import Registry


class HeltecLoraTypedTests(unittest.TestCase):
    def setUp(self):
        self.emu = HeltecLoraEmulator()
        self.dev = HeltecLora(self.emu)

    def test_facts_report_v4r8_defaults(self):
        names = {f['name']: f['value'] for f in self.dev.facts()}
        self.assertEqual(names['freq_hz'], 868_000_000)
        self.assertEqual(names['fem_chip'], 'KCT8103L')
        self.assertTrue(names['sx1262_ok'])

    def test_setting_is_read_back_and_undone_exactly(self):
        r = self.dev.set_reversible('sf', 11)
        self.assertEqual((r['before'], r['after'], r['verified']), (9, 11, True))
        self.assertTrue(self.dev.undo('sf')['exact'])
        self.assertEqual(self.emu.state['sf'], 9)
        with self.assertRaises(HeltecLoraBlocked):
            self.dev.undo('sf')

    def test_eu868_and_policy_refusals_happen_before_send(self):
        bad = (
            ('freq_hz', 915_000_000),
            ('freq_hz', 433_000_000),
            ('sx_power_dbm', 22),
            ('sx_power_dbm', -15),
            ('bw_khz', 62),
            ('firmware', '9.9.9'),
            ('led', 'blink'),
        )
        for name, val in bad:
            with self.subTest(name=name, val=val), self.assertRaises(HeltecLoraBlocked):
                self.dev.set_reversible(name, val)
        with self.assertRaises(HeltecLoraBlocked):
            self.dev.command('send_text', '')
        self.assertEqual(self.emu.history, [])

    def test_drop_writes_never_reports_verified(self):
        self.emu.drop_writes = True
        self.assertFalse(self.dev.set_reversible('led', 'on')['verified'])

    def test_sync_mode_defaults_reversible_and_invalid_rejection(self):
        names = {f['name']: f['value'] for f in self.dev.facts()}
        self.assertEqual(names['sync_mode'], 'private')
        self.assertEqual(names['sync_word'], 0x1424)
        self.assertEqual(names['preset'], 'eu868_default')

        for mode, expected_word in (('public', 0x3444), ('meshtastic', 0x24B4)):
            with self.subTest(mode=mode):
                r = self.dev.set_reversible('sync_mode', mode)
                self.assertEqual((r['before'], r['after'], r['verified']), ('private', mode, True))
                self.assertEqual(self.emu.state['sync_word'], expected_word)
                self.assertTrue(self.dev.undo('sync_mode')['exact'])
                self.assertEqual(self.emu.state['sync_mode'], 'private')
                self.assertEqual(self.emu.state['sync_word'], 0x1424)

        before_len = len(self.emu.history)
        for bad in ('invalid', 'MESHTASTIC', '', None, 0x24B4):
            with self.subTest(bad=bad), self.assertRaises(HeltecLoraBlocked):
                self.dev.set_reversible('sync_mode', bad)
        self.assertEqual(len(self.emu.history), before_len)

    def test_graph_entry_is_pseudonymized_and_emulated(self):
        reg = Registry()
        res = ingest_heltec_lora(reg, self.dev, b'test-salt-16bytes', 'HELTEC-RAW-SN-42')
        self.assertEqual(res['status'], 'OK')
        self.assertEqual(res['sync_mode'], 'private')
        self.assertEqual(res['preset'], 'eu868_default')
        raw = json.dumps(reg.snapshot())
        self.assertNotIn('HELTEC-RAW-SN-42', raw)
        self.assertIn('SIMULATED_VERIFIED', raw)
        self.assertIn('sync_mode', raw)
        self.assertIn('preset', raw)

    def test_ingest_surfaces_sync_mode_and_preset_from_diag_fallback(self):
        class _DiagOnlyDevice:
            def facts(self):
                return [{'name': 'freq_hz', 'value': 869_525_000, 'unit': 'Hz'}]

            def lora_diag(self):
                return {'sync_mode': 'meshtastic', 'preset': 'meshtastic_eu868_longfast'}

        reg = Registry()
        res = ingest_heltec_lora(reg, _DiagOnlyDevice(), b'test-salt-16bytes', 'HELTEC-RAW-SN-99')
        self.assertEqual(res['status'], 'OK')
        self.assertEqual(res['sync_mode'], 'meshtastic')
        self.assertEqual(res['preset'], 'meshtastic_eu868_longfast')
        raw = json.dumps(reg.snapshot())
        self.assertIn('meshtastic_eu868_longfast', raw)


class HeltecLoraWireTests(unittest.TestCase):
    def test_v5_sealed_roundtrip_and_undo_over_loopback_tcp(self):
        psk = 'HeltecTestPSK2026_Strong!'
        bridge = HeltecLoraBridge(psk, '127.0.0.1', port=0, require_sealed=True).start()
        port = bridge._listener.getsockname()[1]
        wire = HeltecLoraWireEmulator('127.0.0.1', port, psk, sealed_v5=True).start()
        try:
            deadline = time.monotonic() + 5.0
            while not bridge.connected() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(bridge.connected(), msg=f'last_error={bridge.last_error}, emu={wire.last_error}')
            self.assertEqual(bridge.channel, 'sealed')

            dev = HeltecLora(HeltecLoraTransport(bridge))
            r = dev.set_reversible('sx_power_dbm', 14)
            self.assertEqual((r['before'], r['after'], r['verified']), (10, 14, True))
            self.assertTrue(dev.undo('sx_power_dbm')['exact'])

            tx = dev.command('send_text', 'ping-868')
            self.assertEqual(tx['result']['bytes'], 8)
            self.assertEqual(wire.sent_frames, [b'ping-868'])

            wire.inject_rx(b'pong-868', rssi_dbm=-64, snr_x4=36)
            pkts = bridge.lora_poll()
            self.assertEqual(len(pkts), 1)
            self.assertEqual(pkts[0]['text'], 'pong-868')
            self.assertEqual(pkts[0]['rssi_dbm'], -64)

            wifi = bridge.set_wifi('MySSID', 'SecretPass123', host='192.168.1.50', port=9876)
            self.assertTrue(wifi['ok'])
            self.assertNotIn('SecretPass123', json.dumps(wifi))

            with self.assertRaises(BridgeUnavailable):
                bridge.call('exec.run', {'command': 'whoami'})
            with self.assertRaises(BridgeUnavailable):
                bridge.run_job('whoami')
        finally:
            wire.stop()
            bridge.close()

    def test_sync_mode_and_meshtastic_preset_roundtrip_and_rejection(self):
        psk = 'HeltecTestPSK2026_Strong!'
        bridge = HeltecLoraBridge(psk, '127.0.0.1', port=0, require_sealed=True).start()
        port = bridge._listener.getsockname()[1]
        wire = HeltecLoraWireEmulator('127.0.0.1', port, psk, sealed_v5=True).start()
        try:
            deadline = time.monotonic() + 5.0
            while not bridge.connected() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(bridge.connected(), msg=f'last_error={bridge.last_error}, emu={wire.last_error}')

            for mode, expected_word in SYNC_MODE_WORDS.items():
                with self.subTest(sync_mode=mode):
                    cfg = bridge.lora_config(sync_mode=mode)
                    self.assertEqual(cfg['sync_mode'], mode)
                    self.assertEqual(cfg['sync_word'], expected_word)
                    st = bridge.lora_status()
                    diag = bridge.lora_diag()
                    self.assertEqual((st['sync_mode'], st['sync_word']), (mode, expected_word))
                    self.assertEqual((diag['sync_mode'], diag['sync_word']), (mode, expected_word))

            cfg = bridge.lora_config(preset='meshtastic_eu868_longfast')
            self.assertEqual(cfg['freq_hz'], 869_525_000)
            self.assertEqual(cfg['sf'], 11)
            self.assertEqual(cfg['bw_khz'], 250)
            self.assertEqual(cfg['cr'], 5)
            self.assertEqual(cfg['sync_mode'], 'meshtastic')
            self.assertEqual(cfg['sync_word'], 0x24B4)
            self.assertEqual(cfg['preset'], 'meshtastic_eu868_longfast')

            st = bridge.lora_status()
            diag = bridge.lora_diag()
            for view in (st, diag):
                self.assertEqual(view['freq_hz'], 869_525_000)
                self.assertEqual(view['sf'], 11)
                self.assertEqual(view['bw_khz'], 250)
                self.assertEqual(view['cr'], 5)
                self.assertEqual(view['sync_mode'], 'meshtastic')
                self.assertEqual(view['sync_word'], 0x24B4)
                self.assertEqual(view['preset'], 'meshtastic_eu868_longfast')

            override = bridge.lora_config(preset='meshtastic_eu868_longfast', sf=12, sx_power_dbm=14)
            self.assertEqual(override['freq_hz'], 869_525_000)
            self.assertEqual(override['sf'], 12)
            self.assertEqual(override['bw_khz'], 250)
            self.assertEqual(override['cr'], 5)
            self.assertEqual(override['sx_power_dbm'], 14)
            self.assertEqual(override['sync_mode'], 'meshtastic')

            restored = bridge.lora_config(preset='eu868_default')
            self.assertEqual(restored['freq_hz'], 868_000_000)
            self.assertEqual(restored['sf'], 7)
            self.assertEqual(restored['bw_khz'], 125)
            self.assertEqual(restored['cr'], 5)
            self.assertEqual(restored['sync_mode'], 'private')
            self.assertEqual(restored['sync_word'], 0x1424)
            self.assertEqual(restored['preset'], 'eu868_default')

            for bad_mode in ('custom', 'MESHTASTIC', '', None, 0x24B4):
                with self.subTest(bad_mode=bad_mode), self.assertRaises(BridgeUnavailable):
                    bridge.lora_config(sync_mode=bad_mode)
            for bad_preset in ('us915_longfast', 'meshtastic', '', None, 123):
                with self.subTest(bad_preset=bad_preset), self.assertRaises(BridgeUnavailable):
                    bridge.lora_config(preset=bad_preset)
        finally:
            wire.stop()
            bridge.close()


class MeshtasticHeaderTests(unittest.TestCase):
    def test_header_roundtrip_defaults_and_flags(self):
        hdr = build_meshtastic_header(0xFFFFFFFF, 0x12345678, 0xCAFEBABE)
        self.assertEqual(len(hdr), 16)
        parsed = parse_meshtastic_header(hdr)
        self.assertEqual(parsed, {
            'dest': 0xFFFFFFFF,
            'sender': 0x12345678,
            'packet_id': 0xCAFEBABE,
            'flags': 0x63,
            'hop_limit': 3,
            'want_ack': False,
            'via_mqtt': False,
            'hop_start': 3,
            'channel_hash': 0x08,
            'next_hop': 0,
            'relay_node': 0,
        })

        hdr_full = build_meshtastic_header(
            dest=0x01020304,
            sender=0x05060708,
            packet_id=0x090A0B0C,
            hop_limit=5,
            want_ack=True,
            via_mqtt=True,
            hop_start=7,
            channel_hash=0xAB,
            next_hop=0xCD,
            relay_node=0xEF,
        )
        self.assertEqual(len(hdr_full), 16)
        parsed_full = parse_meshtastic_header(hdr_full + b'payload')
        self.assertEqual(parsed_full, {
            'dest': 0x01020304,
            'sender': 0x05060708,
            'packet_id': 0x090A0B0C,
            'flags': 0xFD,
            'hop_limit': 5,
            'want_ack': True,
            'via_mqtt': True,
            'hop_start': 7,
            'channel_hash': 0xAB,
            'next_hop': 0xCD,
            'relay_node': 0xEF,
        })

    def test_header_bounds_and_length_validation(self):
        bad_kwargs = (
            {'dest': -1},
            {'dest': 0x100000000},
            {'dest': True},
            {'sender': -1},
            {'sender': 0x100000000},
            {'packet_id': -1},
            {'packet_id': 0x100000000},
            {'hop_limit': -1},
            {'hop_limit': 8},
            {'hop_limit': True},
            {'hop_start': -1},
            {'hop_start': 8},
            {'want_ack': 1},
            {'via_mqtt': 'yes'},
            {'channel_hash': -1},
            {'channel_hash': 256},
            {'next_hop': -1},
            {'next_hop': 256},
            {'relay_node': -1},
            {'relay_node': 256},
        )
        for overrides in bad_kwargs:
            params = {'dest': 1, 'sender': 2, 'packet_id': 3}
            params.update(overrides)
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                build_meshtastic_header(**params)

        for short in (b'', b'\x00' * 15):
            with self.subTest(length=len(short)), self.assertRaises(ValueError):
                parse_meshtastic_header(short)
        for bad_type in ('0' * 16, None, 12345):
            with self.subTest(bad_type=bad_type), self.assertRaises(TypeError):
                parse_meshtastic_header(bad_type)


if __name__ == '__main__':
    unittest.main()
