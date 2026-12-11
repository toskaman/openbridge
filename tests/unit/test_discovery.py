"""MI capability discovery (§3): Meta explains a verified device with
provenance; a deterministic verifier admits only registered skills,
live peers, and closed-vocabulary needs. Nothing executes."""
import hashlib
import json
import unittest


def _device():
    return {'key': 'dev-tv', 'label': 'Android TV', 'category': 'tv',
            'handles': {'WIFI': 'h-tv'}}


def _peers():
    return [{'key': 'dev-w', 'label': 'Smartwatch', 'category': 'watch',
             'handles': {'USB': 'h-w'}}]


def _docs():
    return [{'source': 'vendor-manual-tv',
             'digest': hashlib.sha256(b'doc').hexdigest(),
             'excerpt': 'The TV supports app launch and volume control.'}]


def _good_report():
    return {
        'summary': 'A linked Android TV. Can launch apps and change volume.',
        'capabilities': [
            {'skill_id': 'app_launch', 'peers': [], 'needs': [],
             'verify': 'observe the app on screen'},
            {'skill_id': 'tv_volume_step', 'peers': ['Smartwatch'],
             'needs': ['permission'], 'verify': 'hear the volume change'}],
        'combinations': [
            {'title': 'Watch remote for the TV',
             'skills': ['app_launch'], 'devices': ['Smartwatch'],
             'needs': ['permission']}],
        'unknowns': ['Bluetooth support is not in telemetry.'],
        'test_plan': ['Launch one app and observe the screen.'],
    }


class VerifyReport(unittest.TestCase):
    def test_grounded_report_accepted(self):
        from src.ai import discovery as disc
        rep = disc.verify_report(_good_report(), _device(), _peers(), _docs(), _docs())
        self.assertEqual(len(rep['capabilities']), 2)
        self.assertEqual(len(rep['combinations']), 1)
        self.assertEqual(rep['dropped'], [])
        self.assertEqual(rep['verified_devices'], ['Android TV', 'Smartwatch'])
        self.assertEqual(rep['doc_digests'], [_docs()[0]['digest']])

    def test_invented_skill_dropped_openly(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'].append(
            {'skill_id': 'backdoor_install', 'peers': [], 'needs': [],
             'verify': 'none'})
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(len(rep['capabilities']), 2)
        self.assertEqual(len(rep['dropped']), 1)
        self.assertIn('backdoor_install', rep['dropped'][0]['reason'])

    def test_ghost_peer_dropped(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'][0]['peers'] = ['Stranger Phone']
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(rep['capabilities'][0]['peers'], [])
        self.assertEqual(len(rep['dropped']), 1)

    def test_open_vocabulary_need_dropped(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'][0]['needs'] = ['root the device']
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(rep['capabilities'][0]['needs'], [])
        self.assertEqual(len(rep['dropped']), 1)

    def test_oversized_summary_rejected(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['summary'] = 'x' * 5000
        with self.assertRaises(disc.DiscoveryError):
            disc.verify_report(doc, _device(), _peers(), _docs(), _docs())

    def test_bad_shape_rejected(self):
        from src.ai import discovery as disc
        with self.assertRaises(disc.DiscoveryError):
            disc.verify_report({'summary': 'x'}, _device(), _peers(), _docs(), _docs())

    def test_wrong_audience_skill_dropped(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'].append(
            {'skill_id': 'pc_run', 'peers': [], 'needs': [],
             'verify': 'none'})
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(len(rep['capabilities']), 2)
        self.assertEqual(len(rep['dropped']), 1)
        self.assertIn('not usable', rep['dropped'][0]['reason'])

    def test_no_link_device_drops_all_skills(self):
        from src.ai import discovery as disc
        dev = _device()
        dev['handles'] = {}
        rep = disc.verify_report(_good_report(), dev, _peers(), _docs(), _docs())
        self.assertEqual(rep['capabilities'], [])
        self.assertEqual(len(rep['dropped']), 2)

    def test_decorated_peer_label_matched(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'][1]['peers'] = ['Smartwatch (watch)']
        doc['combinations'][0]['devices'] = ['Smartwatch (watch)']
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(rep['capabilities'][1]['peers'], ['Smartwatch'])
        self.assertEqual(rep['combinations'][0]['devices'], ['Smartwatch'])
        self.assertEqual(rep['dropped'], [])

    def test_empty_unknown_string_dropped_not_fatal(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['unknowns'] = ['']
        doc['test_plan'] = ['  ']
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(rep['unknowns'], [])
        self.assertEqual(rep['test_plan'], [])
        self.assertEqual(len(rep['dropped']), 2)

    def test_genuinely_unknown_paren_label_still_ghost(self):
        from src.ai import discovery as disc
        doc = _good_report()
        doc['capabilities'][0]['peers'] = ['Stranger Phone (phone)']
        rep = disc.verify_report(doc, _device(), _peers(), _docs(), _docs())
        self.assertEqual(rep['capabilities'][0]['peers'], [])
        self.assertEqual(len(rep['dropped']), 1)


class ExplainDevice(unittest.TestCase):
    def test_full_bridge_with_stub_proposer(self):
        from src.ai import discovery as disc
        content = json.dumps(_good_report())
        proposer = lambda prompt: {'model_id': 'stub', 'endpoint': 'stub',
                                   'content': content}
        rep = disc.explain_device(_device(), _peers(), _docs(), proposer)
        self.assertEqual(len(rep['capabilities']), 2)
        self.assertEqual(rep['model_run']['provider'], 'meta')
        self.assertEqual(rep['model_run']['model'], 'stub')
        self.assertIn('reply_sha256', rep)

    def test_malformed_reply_rejected(self):
        from src.ai import discovery as disc
        proposer = lambda prompt: {'model_id': 's', 'endpoint': 's',
                                   'content': '{not json'}
        with self.assertRaises(disc.DiscoveryError):
            disc.explain_device(_device(), _peers(), _docs(), proposer)

    def test_prompt_contains_only_labels_and_docs(self):
        from src.ai import discovery as disc
        p = disc.build_prompt(_device(), _peers(), _docs())
        self.assertIn('Android TV', p)
        self.assertNotIn('dev-tv', p)
        self.assertIn('vendor-manual-tv', p)
        self.assertIn('hypothesis', p.lower())

    def test_prompt_lists_verified_candidates(self):
        from src.ai import discovery as disc
        p = disc.build_prompt(_device(), _peers(), _docs())
        self.assertIn('Candidate skills for THIS device (verified)', p)
        self.assertIn('tv_volume_step', p)

    def test_prompt_glosses_with_registry_plain_and_options(self):
        from src.ai import discovery as disc
        vac = {'key': 'd-v', 'label': 'Aspirateur', 'category': 'vacuum',
               'handles': {'WIFI': 'h'}}
        p = disc.build_prompt(vac, [], [])
        self.assertIn('vacuum_command', p)
        self.assertIn('Tuya', p)
        self.assertIn('options: start', p)
        self.assertNotIn('tv_sleep', p.split('Skills:')[0])

    def test_prompt_demands_enumeration_and_precise_unknowns(self):
        from src.ai import discovery as disc
        p = disc.build_prompt(_device(), _peers(), _docs())
        self.assertIn('never stop after the first', p)
        self.assertIn('ONLY genuine gaps', p)


class IngestMdnsAirGradient(unittest.TestCase):
    def test_airgradient_capability_and_no_plaintext_serialno(self):
        from src.fabric.contracts import Capability, Identifier, opaque
        from src.fabric.discovery import ingest_mdns
        from src.fabric.registry import Registry

        salt = b'\x11' * 32
        serial = 'AG-SECRET-987654'
        registry = Registry()
        mdns_result = {
            'status': 'OK',
            'packets': 1,
            'instances': [{
                'service': '_airgradient._tcp',
                'instance': 'AirGradient Office',
                'host': 'airgradient-office.local',
                'category': 'sensor',
                'addresses': ['192.168.1.42'],
                'port': 80,
                'txt': {
                    'serialno': serial,
                    'model': 'I-9PSL',
                    'fw_ver': '3.1.1',
                },
            }],
        }

        out = ingest_mdns(registry, mdns_result, salt)
        self.assertEqual(out, {'ingested': 1, 'capped': 0})
        self.assertEqual(len(registry.devices), 1)

        dev = next(iter(registry.devices.values()))
        expected_cap = Capability(
            'airgradient_status', 'observe', 'IMPLEMENTED_UNVERIFIED', 'MDNS', '_airgradient._tcp'
        )
        caps = dev.get('capabilities', [])
        cap_values = list(caps.values()) if isinstance(caps, dict) else list(caps)
        self.assertIn(expected_cap, cap_values)

        expected_id = Identifier(
            'airgradient_serial', opaque('airgradient_serial', serial.lower(), salt), True
        )
        self.assertIn(expected_id, dev['identifiers'])
        self.assertEqual(dev['endpoints']['_airgradient._tcp'], ('192.168.1.42', 80))

        self.assertNotIn(serial, repr(dev.get('observations', [])))
        self.assertNotIn(serial.lower(), repr(dev.get('observations', [])))
        snap_json = json.dumps(registry.snapshot())
        self.assertIn('airgradient_status', snap_json)
        self.assertNotIn(serial, snap_json)
        self.assertNotIn(serial.lower(), snap_json)
        self.assertNotIn('serialno', snap_json)


class IngestMdnsShellyHtG3(unittest.TestCase):
    def test_mdns_service_registered_and_shelly_ht_g3_ingested_without_leaks(self):
        from src.fabric import mdns
        from src.fabric.contracts import Capability, Identifier, opaque
        from src.fabric.discovery import ingest_mdns
        from src.fabric.registry import Registry

        self.assertIn('_shelly._tcp', mdns.SERVICE_TYPES)
        self.assertEqual(mdns.CATEGORY.get('_shelly._tcp'), 'iot')

        salt = b'\x22' * 32
        raw_id = 'shellyhtg3-f85b1b014744'
        registry = Registry()
        mdns_result = {
            'status': 'OK',
            'packets': 1,
            'instances': [{
                'service': '_shelly._tcp',
                'instance': raw_id,
                'host': raw_id + '.local',
                'category': 'iot',
                'addresses': ['192.168.1.28'],
                'port': 80,
                'txt': {
                    'id': raw_id,
                    'gen': '3',
                    'app': 'S3SN-0U12A',
                    'ver': '1.4.4',
                },
            }],
        }

        out = ingest_mdns(registry, mdns_result, salt)
        self.assertEqual(out, {'ingested': 1, 'capped': 0})
        dev = next(iter(registry.devices.values()))
        self.assertEqual(dev['category'], 'sensor')
        expected_cap = Capability('shelly_ht_g3_status', 'observe', 'IMPLEMENTED_UNVERIFIED', 'MDNS', '_shelly._tcp')
        caps = dev.get('capabilities', [])
        cap_values = list(caps.values()) if isinstance(caps, dict) else list(caps)
        self.assertIn(expected_cap, cap_values)
        expected_id = Identifier('shelly_id', opaque('shelly_id', raw_id.lower(), salt), True)
        self.assertIn(expected_id, dev['identifiers'])
        self.assertEqual(dev['endpoints']['_shelly._tcp'], ('192.168.1.28', 80))

        snap_json = json.dumps(registry.snapshot())
        self.assertIn('shelly_ht_g3_status', snap_json)
        self.assertNotIn(raw_id, snap_json)
        self.assertNotIn('192.168.1.28', snap_json)

    def test_http_shelly_mdns_cannot_put_mac_in_graph_label(self):
        from src.fabric.discovery import ingest_mdns
        from src.fabric.registry import Registry

        raw_id = 'shellyhtg3-f85b1b014744'
        registry = Registry()
        result = {
            'status': 'OK',
            'packets': 1,
            'instances': [
                {
                    'service': '_http._tcp',
                    'instance': raw_id,
                    'host': raw_id + '.local',
                    'category': 'iot',
                    'addresses': ['192.168.1.28'],
                    'port': 80,
                    'txt': {'path': '/'},
                },
                {
                    'service': '_shelly._tcp',
                    'instance': raw_id,
                    'host': raw_id + '.local',
                    'category': 'iot',
                    'addresses': ['192.168.1.28'],
                    'port': 80,
                    'txt': {'id': raw_id, 'gen': '3', 'app': 'S3HTG3'},
                },
            ],
        }

        out = ingest_mdns(registry, result, b'\x44' * 32)
        self.assertEqual(out, {'ingested': 2, 'capped': 0})
        self.assertEqual(len(registry.devices), 1)
        dev = next(iter(registry.devices.values()))
        self.assertEqual(dev['label'], 'Shelly H&T Gen3')
        dumped = json.dumps(registry.snapshot())
        self.assertNotIn(raw_id, dumped)
        self.assertNotIn('shellyhtg3-', dumped)

    def test_shelly_txt_mac_labels_and_reverse_merge_order_are_opaque(self):
        from src.fabric.discovery import ingest_mdns
        from src.fabric.registry import Registry

        raw_id = 'shellyhtg3-f85b1b014744'

        def instance(service, txt):
            return {
                'service': service,
                'instance': raw_id,
                'host': raw_id + '.local',
                'category': 'iot',
                'addresses': ['192.168.1.28'],
                'port': 80,
                'txt': txt,
            }

        mac_labels = ('F85B1B014744', 'F8:5B:1B:01:47:44', 'F8-5B-1B-01-47-44')
        for http_first in (True, False):
            for mac_label in mac_labels:
                with self.subTest(http_first=http_first, mac_label=mac_label):
                    http = instance('_http._tcp', {'path': '/', 'name': mac_label})
                    shelly = instance('_shelly._tcp', {'id': raw_id, 'gen': '3', 'app': 'S3HTG3', 'name': mac_label})
                    registry = Registry()
                    ingest_mdns(registry, {'instances': [http, shelly] if http_first else [shelly, http]}, b'\x55' * 32)
                    self.assertEqual(len(registry.devices), 1)
                    dev = next(iter(registry.devices.values()))
                    self.assertEqual(dev['label'], 'Shelly H&T Gen3')
                    dumped = json.dumps(registry.snapshot())
                    self.assertNotIn(raw_id, dumped)
                    self.assertNotIn(mac_label.replace(':', '').replace('-', ''), dumped)

    def test_discovery_run_shelly_probe_handles_sleeping_and_awake_non_blocking(self):
        from src.adapters.shelly_ht_g3 import ShellyHtG3
        from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator
        from src.fabric.discovery import run

        fake_mdns = lambda t: {
            'status': 'OK',
            'packets': 1,
            'instances': [{
                'service': '_shelly._tcp',
                'instance': 'shellyhtg3-f85b1b014744',
                'host': 'shellyhtg3-f85b1b014744.local',
                'category': 'iot',
                'addresses': ['192.168.1.28'],
                'port': 80,
                'txt': {'id': 'shellyhtg3-f85b1b014744', 'gen': '3', 'app': 'S3HTG3'},
            }],
        }

        sleeping_emu = ShellyHtG3Emulator(sleeping=True)
        snap_sleep, _ = run(
            {'shelly_probe': lambda ip, port: ShellyHtG3(sleeping_emu)},
            b'\x33' * 32,
            providers=('mdns', 'shelly_ht_g3'),
            mdns_fn=fake_mdns,
        )
        self.assertEqual(snap_sleep['providers']['shelly_probe']['checked'], 1)
        self.assertEqual(snap_sleep['providers']['shelly_probe']['sleeping'], 1)
        self.assertEqual(snap_sleep['providers']['shelly_probe']['errors'], [])
        self.assertIn('sleeping_no_data', json.dumps(snap_sleep))

        awake_emu = ShellyHtG3Emulator(temperature_c=22.4, humidity_pct=48.0, sleeping=False)
        snap_awake, _ = run(
            {'shelly_probe': lambda ip, port: ShellyHtG3(awake_emu)},
            b'\x33' * 32,
            providers=('mdns', 'shelly_ht_g3'),
            mdns_fn=fake_mdns,
        )
        self.assertEqual(snap_awake['providers']['shelly_probe']['awake'], 1)
        dumped_awake = json.dumps(snap_awake)
        self.assertIn('22.4', dumped_awake)
        self.assertNotIn('192.168.1.28', dumped_awake)


if __name__ == '__main__':
    unittest.main(verbosity=2)
