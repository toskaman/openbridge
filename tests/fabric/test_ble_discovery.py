import unittest
from src.fabric import ble_local
from src.fabric.discovery import run, ingest_ble
from src.fabric.registry import Registry


class BleTests(unittest.TestCase):
    def test_address_kinds(self):
        self.assertEqual(ble_local.address_kind('C1:22:33:44:55:66'),'static_random')
        self.assertEqual(ble_local.address_kind('4A:22:33:44:55:66'),'resolvable_private')
        self.assertEqual(ble_local.address_kind('zz'),'unknown')

    def test_scan_is_bounded_and_errors_are_statuses(self):
        async def ok():return [ble_local.normalize('C1:22:33:44:55:66','Thermo',-60,{76:b'x'},['0000181a-0000-1000-8000-00805f9b34fb'],{})]
        r=ble_local.scan(99,scanner=ok);self.assertEqual((r['status'],r['seconds']),('OK',ble_local.MAX_SECONDS))
        async def boom():raise OSError('radio off')
        self.assertEqual(ble_local.scan(1,scanner=boom)['status'],'BLE_UNAVAILABLE')

    def test_scan_subprocess_path_normalizes_child_rows(self):
        import json as _json
        import subprocess as _sp
        from types import SimpleNamespace
        from unittest import mock

        rows = [['C1:22:33:44:55:66', 'Thermo', -60, {'76': '78'}, ['0000181a-0000-1000-8000-00805f9b34fb'], {}]]
        fake = SimpleNamespace(returncode=0, stdout=_json.dumps(rows), stderr='')
        with mock.patch.object(ble_local, 'available', return_value=True), \
                mock.patch.object(ble_local.subprocess, 'run', return_value=fake) as run_mock:
            r = ble_local.scan(2)
        self.assertEqual(r['status'], 'OK')
        self.assertEqual(r['devices'][0]['name'], 'Thermo')
        self.assertEqual(r['devices'][0]['company_ids'], [76])
        self.assertEqual(run_mock.call_args.kwargs['timeout'], 12)
        self.assertNotIn(_sp.TimeoutExpired, ())  # sanity: subprocess imported in parent too

    def test_scan_subprocess_timeout_and_child_error_are_statuses(self):
        import subprocess as _sp
        from types import SimpleNamespace
        from unittest import mock

        with mock.patch.object(ble_local, 'available', return_value=True), \
                mock.patch.object(ble_local.subprocess, 'run',
                                  side_effect=_sp.TimeoutExpired(cmd='ble', timeout=12)):
            self.assertEqual(ble_local.scan(2), {'status': 'TIMEOUT', 'devices': []})
        fake = SimpleNamespace(returncode=1, stdout='', stderr='noise\nBLE_ERR:OSError\n')
        with mock.patch.object(ble_local, 'available', return_value=True), \
                mock.patch.object(ble_local.subprocess, 'run', return_value=fake):
            self.assertEqual(ble_local.scan(2),
                             {'status': 'BLE_UNAVAILABLE', 'reason': 'OSError', 'devices': []})

    def test_ble_devices_observe_only_and_private_addresses_not_merged(self):
        r=Registry()
        devs=[ble_local.normalize('4A:22:33:44:55:66','Watch',-70,{},[],{}),ble_local.normalize('C1:22:33:44:55:66','Thermo',-60,{76:b''},[],{})]
        ingest_ble(r,{'devices':devs},b's');ingest_ble(r,{'devices':devs[1:]},b's')
        snap=r.snapshot();self.assertEqual(len(snap['devices']),2)   # static address merged across scans
        self.assertTrue(all(l['grants']==['observe'] for l in snap['links']))
        self.assertNotIn('C1:22:33',str(snap))

    def test_discovery_run_combines_providers(self):
        fake_mdns=lambda t:{'status':'OK','packets':1,'instances':[{'service':'_googlecast._tcp','instance':'TV','host':'tv.local','port':8009,'addresses':['192.168.1.40'],'txt':{'id':'abc','fn':'Salon'},'category':'media'}]}
        async def none():return []
        snap,_=run({'ble_scan':lambda:ble_local.scan(1,scanner=none)},b's',providers=('mdns','ble'),mdns_fn=fake_mdns)
        self.assertEqual(snap['providers']['mdns']['instances'],1);self.assertEqual(snap['providers']['ble']['status'],'OK')
        self.assertEqual(snap['devices'][0]['label'],'Salon')


class LabelTests(unittest.TestCase):
    def test_company_label_without_name(self):
        r=Registry();ingest_ble(r,{'devices':[ble_local.normalize('4A:00:00:00:00:01','',-50,{76:b''},[],{})]},b's')
        self.assertEqual(r.snapshot()['devices'][0]['label'],'Apple device (BLE)')

    def test_shelly_company_label_without_name(self):
        r = Registry()
        ingest_ble(r, {'devices': [ble_local.normalize('C1:00:00:00:00:02', '', -55, {2985: b''}, [], {})]}, b's')
        self.assertEqual(r.snapshot()['devices'][0]['label'], 'Shelly device (BLE)')


class BthomeV2BleTests(unittest.TestCase):
    def test_normalize_preserves_bounded_bthome_v2_and_keeps_compat(self):
        plain = ble_local.normalize('C1:22:33:44:55:66', 'Plain', -60, {}, [], {})
        self.assertNotIn('service_data_bthome', plain)

        oversized = bytes([0x40]) + b'\x01' * 90
        norm = ble_local.normalize('C1:22:33:44:55:66', 'Shelly', -62, {2985: b'\x01'}, [], {ble_local.BTHOME_V2_UUID: oversized})
        self.assertIn('service_data_bthome', norm)
        self.assertEqual(len(norm['service_data_bthome']), ble_local.MAX_BTHOME_BYTES * 2)

    def test_ingest_ble_decodes_bthome_v2_sensor_and_encrypted_without_leaking_mac(self):
        from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator
        emu = ShellyHtG3Emulator(temperature_c=21.75, humidity_pct=49.5, battery_pct=92)
        frame = emu.encode_bthome_v2(packet_id=12, encrypted=False)
        dev_adv = ble_local.normalize('C1:5B:1B:01:47:44', 'SBHT-003C', -59, {2985: b''}, [], {ble_local.BTHOME_V2_UUID: frame})

        r = Registry()
        rep = ingest_ble(r, {'devices': [dev_adv]}, b'salt')
        self.assertEqual(rep, {'ingested': 1, 'capped': 0})
        snap = r.snapshot()
        self.assertEqual(snap['devices'][0]['category'], 'sensor')
        self.assertTrue(all(l['grants'] == ['observe'] for l in snap['links']))
        dumped = str(snap)
        self.assertNotIn('C1:5B:1B', dumped)
        self.assertIn('shelly_ht_g3_status', dumped)
        self.assertIn('21.75', dumped)
        self.assertIn('49.5', dumped)
        self.assertIn('92', dumped)

        enc_frame = emu.encode_bthome_v2(encrypted=True)
        enc_adv = ble_local.normalize('C2:5B:1B:01:47:44', '', -64, {2985: b''}, [], {ble_local.BTHOME_V2_UUID: enc_frame})
        r_enc = Registry()
        ingest_ble(r_enc, {'devices': [enc_adv]}, b'salt')
        snap_enc = r_enc.snapshot()
        self.assertEqual(snap_enc['devices'][0]['category'], 'sensor')
        self.assertIn('bthome_encrypted', str(snap_enc))
        self.assertNotIn('temperature_c', str(snap_enc))

        bad_adv = ble_local.normalize('C3:5B:1B:01:47:44', 'Bad', -70, {}, [], {ble_local.BTHOME_V2_UUID: b'\x20\x01\x02'})
        r_bad = Registry()
        self.assertEqual(ingest_ble(r_bad, {'devices': [bad_adv]}, b'salt'), {'ingested': 1, 'capped': 0})
        self.assertEqual(r_bad.snapshot()['devices'][0]['category'], 'ble')


class CapToleranceTests(unittest.TestCase):
    def test_capped_devices_skipped_merges_still_apply(self):
        from unittest import mock
        import src.fabric.registry as REG
        r = Registry()
        known = ble_local.normalize('C1:22:33:44:55:66', 'Thermo', -60, {76: b''}, [], {})
        rep = ingest_ble(r, {'devices': [known]}, b's')
        self.assertEqual(rep, {'ingested': 1, 'capped': 0})
        with mock.patch.object(REG, 'MAX_DEVICES', 1):
            new = ble_local.normalize('C1:22:33:44:55:77', 'New', -61, {76: b''}, [], {})
            rep = ingest_ble(r, {'devices': [new, known]}, b's')
            self.assertEqual(rep, {'ingested': 1, 'capped': 1})   # new refused, known merged
            self.assertEqual(len(r.snapshot()['devices']), 1)
