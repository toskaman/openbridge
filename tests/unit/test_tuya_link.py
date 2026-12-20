"""No-cloud Tuya linking: local key from the command line or the config, never Tuya Cloud.

The module is run in a subprocess so the real optional dependency cannot leak in. A fake
`tinytuya` on PYTHONPATH raises if `Cloud` is instantiated or any socket is opened, and returns
one DP from `Device.status()`.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dev import tuya_link
from src.adapters import tuya_local as t

ROOT = Path(__file__).resolve().parents[2]

FAKE_TINYTUYA = '''\
import os
import socket

class Cloud:
    def __init__(self, *args, **kwargs):
        raise AssertionError("tinytuya.Cloud must not be instantiated in no-cloud mode")

def _no_socket(*args, **kwargs):
    raise AssertionError("network socket used")

socket.socket = _no_socket

class Device:
    def __init__(self, *args, **kwargs):
        self.args = args

    def set_socketTimeout(self, seconds):
        pass

    def status(self):
        mode = os.environ.get('FAKE_TUYA_STATUS')
        if mode == 'fail':
            return {'error': 'offline'}
        if mode == 'raise':
            raise RuntimeError('offline')
        if mode == 'none':
            return {'dps': None}
        return {"dps": {"1": True}}
'''


class TuyaLinkTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fake = self.root / 'fake_tinytuya'
        self.fake.mkdir()
        (self.fake / 'tinytuya.py').write_text(FAKE_TINYTUYA, encoding='utf-8')
        self.local = self.root / 'localappdata'
        self.local.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_config(self, name, data):
        data = {'profile': 'tuya-vacuum-v1', **data}
        path = self.root / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def run_cli(self, *args, extra_env=None, fake_dir=None):
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join([str(fake_dir or self.fake), str(ROOT)])
        env['LOCALAPPDATA'] = str(self.local)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, '-m', 'dev.tuya_link', *args],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)

    def run_link(self, config, *args, extra_env=None, fake_dir=None):
        return self.run_cli('--config', str(config), *args, extra_env=extra_env, fake_dir=fake_dir)

    def linked(self):
        path = self.local / 'OpenBridge' / 'tuya.json'
        return json.loads(path.read_text(encoding='utf-8'))

    def broken_tinytuya(self):
        path = self.root / 'broken_tinytuya'
        path.mkdir()
        (path / 'tinytuya.py').write_text(
            'raise ImportError("fake tinytuya is intentionally unavailable")\n', encoding='utf-8')
        return path

    def test_local_key_without_cloud_writes_expected_file(self):
        config = self.write_config('local.json', {
            'device_id': 'dev-1', 'ip_address': '127.0.0.1', 'protocol_version': '3.4'})
        result = self.run_link(config, '--local-key', '0123456789abcdef')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.linked()
        self.assertEqual(set(data), {'schema', 'profile', 'device_id', 'ip', 'local_key', 'version', 'source'})
        self.assertEqual(data['schema'], 2)
        self.assertEqual(data['profile'], 'tuya-vacuum-v1')
        self.assertEqual(data['device_id'], 'dev-1')
        self.assertEqual(data['ip'], '127.0.0.1')
        self.assertEqual(data['local_key'], '0123456789abcdef')
        self.assertEqual(data['version'], '3.4')
        self.assertIn('cloud not used', data['source'])
        self.assertIn('local handshake: OK, 1 DPs', result.stdout)
        self.assertNotIn('0123456789abcdef', result.stdout + result.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json.tmp').exists())

    def test_no_cloud_reads_key_from_config(self):
        config = self.write_config('saved.json', {
            'device_id': 'dev-2', 'ip_address': '127.0.0.2',
            'local_key': 'fedcba9876543210', 'protocol_version': '3.4'})
        result = self.run_link(config, '--no-cloud')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.linked()
        self.assertEqual(data['local_key'], 'fedcba9876543210')
        self.assertIn('cloud not used', data['source'])
        self.assertIn('local handshake: OK, 1 DPs', result.stdout)
        self.assertNotIn('fedcba9876543210', result.stdout + result.stderr)

    def test_missing_cloud_and_key_names_both_modes(self):
        config = self.write_config('empty.json', {'device_id': 'dev-3', 'ip_address': '127.0.0.3'})
        result = self.run_link(config)
        self.assertNotEqual(result.returncode, 0)
        output = result.stdout + result.stderr
        self.assertIn('--local-key', output)
        self.assertIn('--no-cloud', output)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_missing_profile_is_rejected_before_writing(self):
        config = self.write_config('no-profile.json', {
            'device_id': 'dev-15', 'ip_address': '127.0.0.15', 'local_key': '1234509876543210', 'profile': None})
        result = self.run_link(config, '--no-cloud', '--no-verify')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('profile', result.stdout + result.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_unknown_profile_is_rejected_before_writing(self):
        config = self.write_config('unknown-profile.json', {
            'device_id': 'dev-16', 'ip_address': '127.0.0.16', 'local_key': '1234509876543211',
            'profile': 'not-a-real-profile'})
        result = self.run_link(config, '--no-cloud', '--no-verify')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Unknown profile', result.stdout + result.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_incomplete_registered_profile_is_rejected_before_writing(self):
        config = self.write_config('incomplete-profile.json', {
            'device_id': 'dev-17', 'ip_address': '127.0.0.17', 'local_key': '1234509876543212',
            'profile': 'incomplete'})
        incomplete = dict(t.PROFILES['tuya-vacuum-v1'])
        del incomplete['commands']
        with mock.patch.dict(t.PROFILES, {'incomplete': incomplete}), \
                mock.patch.dict(os.environ, {'LOCALAPPDATA': str(self.local)}), \
                mock.patch.object(sys, 'argv', ['dev.tuya_link', '--config', str(config),
                                               '--no-cloud', '--no-verify']):
            with self.assertRaises(SystemExit) as caught:
                tuya_link.main()
        self.assertIn('incomplete', str(caught.exception))
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_short_local_key_is_rejected_before_writing(self):
        config = self.write_config('short.json', {'device_id': 'dev-4', 'ip_address': '127.0.0.4'})
        result = self.run_link(config, '--local-key', 'short')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('16', result.stdout + result.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_no_cloud_ignores_a_cloud_object_in_the_config(self):
        config = self.write_config('saved-with-cloud.json', {
            'device_id': 'dev-7', 'ip_address': '127.0.0.7', 'local_key': '1122334455667788',
            'cloud': {'api_key': 'unused', 'api_secret': 'unused', 'region': 'eu'}})
        result = self.run_link(config, '--no-cloud')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '1122334455667788')

    def test_failed_local_handshake_exits_2_but_keeps_the_file(self):
        config = self.write_config('offline.json', {
            'device_id': 'dev-6', 'ip_address': '127.0.0.6', 'protocol_version': '3.4'})
        result = self.run_link(config, '--local-key', '0011223344556677',
                               extra_env={'FAKE_TUYA_STATUS': 'fail'})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '0011223344556677')
        self.assertIn('local handshake:', result.stdout)

    def test_local_key_wins_even_when_config_has_a_cloud_object(self):
        config = self.write_config('with-cloud.json', {
            'device_id': 'dev-5', 'ip_address': '127.0.0.5',
            'cloud': {'api_key': 'unused', 'api_secret': 'unused', 'region': 'eu'}})
        result = self.run_link(config, '--local-key', 'abcdef0123456789')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], 'abcdef0123456789')

    def test_empty_cloud_falls_back_to_saved_local_key_without_a_flag(self):
        config = self.write_config('empty-cloud.json', {
            'device_id': 'dev-8', 'ip_address': '127.0.0.8', 'local_key': '8877665544332211',
            'cloud': {}})
        result = self.run_link(config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.linked()
        self.assertEqual(data['local_key'], '8877665544332211')
        self.assertIn('cloud not used', data['source'])

    def test_no_verify_writes_without_importing_tinytuya(self):
        config = self.write_config('offline-write.json', {
            'device_id': 'dev-9', 'ip_address': '127.0.0.9'})
        result = self.run_link(config, '--local-key', '9988776655443322', '--no-verify',
                               fake_dir=self.broken_tinytuya())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '9988776655443322')
        self.assertIn('local handshake skipped', result.stdout)
        self.assertNotIn('9988776655443322', result.stdout + result.stderr)

    def test_missing_tinytuya_still_writes_file_and_exits_2(self):
        config = self.write_config('no-dependency.json', {
            'device_id': 'dev-10', 'ip_address': '127.0.0.10'})
        result = self.run_link(config, '--local-key', '1029384756657483',
                               fake_dir=self.broken_tinytuya())
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '1029384756657483')
        self.assertIn('tinytuya unavailable', result.stdout)

    def test_status_exception_exits_2_and_keeps_file(self):
        config = self.write_config('status-raise.json', {
            'device_id': 'dev-11', 'ip_address': '127.0.0.11'})
        result = self.run_link(config, '--local-key', '5647382910564738',
                               extra_env={'FAKE_TUYA_STATUS': 'raise'})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '5647382910564738')
        self.assertIn('local handshake failed: RuntimeError', result.stdout)

    def test_dps_none_exits_2_without_traceback(self):
        config = self.write_config('status-none.json', {
            'device_id': 'dev-12', 'ip_address': '127.0.0.12'})
        result = self.run_link(config, '--local-key', '9182736455091827',
                               extra_env={'FAKE_TUYA_STATUS': 'none'})
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], '9182736455091827')
        self.assertNotIn('Traceback', result.stdout + result.stderr)
        self.assertIn("'dps': None", result.stdout)

    def test_local_key_and_no_cloud_are_mutually_exclusive(self):
        config = self.write_config('both-modes.json', {
            'device_id': 'dev-13', 'ip_address': '127.0.0.13', 'local_key': '1234567890abcdef'})
        result = self.run_link(config, '--local-key', '1234567890abcdef', '--no-cloud')
        self.assertEqual(result.returncode, 2)
        self.assertIn('not allowed with argument', result.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_no_cloud_no_verify_writes_without_a_dependency(self):
        config = self.write_config('offline-saved.json', {
            'device_id': 'dev-14', 'ip_address': '127.0.0.14', 'local_key': 'abcdef1234567890'})
        result = self.run_link(config, '--no-cloud', '--no-verify',
                               fake_dir=self.broken_tinytuya())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.linked()['local_key'], 'abcdef1234567890')
        self.assertIn('local handshake skipped', result.stdout)

    def test_add_list_and_remove_multi_device_lifecycle(self):
        vac_cfg = self.write_config('vac.json', {
            'profile': 'tuya-vacuum-v1', 'device_id': 'dev-vac', 'ip_address': '192.168.1.25',
            'local_key': '1111222233334444', 'label': 'Aspirateur'})
        sw_cfg = self.write_config('sw.json', {
            'profile': 'tuya-switch-v1', 'device_id': 'dev-sw', 'ip_address': '192.168.1.42',
            'local_key': '5555666677778888', 'protocol_version': '3.3', 'label': 'Lampe salon'})

        # First --add writes schema 2
        r1 = self.run_link(vac_cfg, '--add', '--no-cloud', '--no-verify')
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        d1 = self.linked()
        self.assertEqual(d1['schema'], 2)
        self.assertEqual(d1['device_id'], 'dev-vac')
        self.assertEqual(d1['label'], 'Aspirateur')

        # Second --add upgrades to schema 3
        r2 = self.run_link(sw_cfg, '--add', '--no-cloud', '--no-verify')
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        d2 = self.linked()
        self.assertEqual(d2['schema'], 3)
        self.assertEqual([x['device_id'] for x in d2['devices']], ['dev-vac', 'dev-sw'])

        # Upsert existing device_id updates in place without duplicating
        sw_cfg_updated = self.write_config('sw-upd.json', {
            'profile': 'tuya-switch-v1', 'device_id': 'dev-sw', 'ip_address': '192.168.1.99',
            'local_key': '5555666677778888', 'protocol_version': '3.3', 'label': 'Lampe salon'})
        r3 = self.run_link(sw_cfg_updated, '--add', '--no-cloud', '--no-verify')
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        d3 = self.linked()
        self.assertEqual(d3['schema'], 3)
        self.assertEqual(len(d3['devices']), 2)
        self.assertEqual(d3['devices'][1]['ip'], '192.168.1.99')

        # --list displays linked devices without ever printing local keys
        r_list = self.run_cli('--list')
        self.assertEqual(r_list.returncode, 0, r_list.stdout + r_list.stderr)
        self.assertIn('dev-vac', r_list.stdout)
        self.assertIn('dev-sw', r_list.stdout)
        self.assertIn('tuya-switch-v1', r_list.stdout)
        self.assertIn('Lampe salon', r_list.stdout)
        self.assertNotIn('1111222233334444', r_list.stdout + r_list.stderr)
        self.assertNotIn('5555666677778888', r_list.stdout + r_list.stderr)

        # --remove unknown device fails cleanly
        r_bad = self.run_cli('--remove', 'does-not-exist')
        self.assertNotEqual(r_bad.returncode, 0)

        # --remove downgrades schema 3 back to schema 2 when 1 device remains
        r_rem1 = self.run_cli('--remove', 'dev-sw')
        self.assertEqual(r_rem1.returncode, 0, r_rem1.stdout + r_rem1.stderr)
        d4 = self.linked()
        self.assertEqual(d4['schema'], 2)
        self.assertEqual(d4['device_id'], 'dev-vac')

        # --remove last device deletes tuya.json
        r_rem2 = self.run_cli('--remove', 'dev-vac')
        self.assertEqual(r_rem2.returncode, 0, r_rem2.stdout + r_rem2.stderr)
        self.assertFalse((self.local / 'OpenBridge' / 'tuya.json').exists())

    def test_scan_and_auto_ip_use_scan_lan(self):
        fake_found = [{'device_id': 'bf-auto-1', 'ip': '192.168.1.77', 'version': '3.3',
                       'product_key': 'pk-tea232', 'active': 2, 'encrypt': True}]
        with mock.patch.object(t, 'scan_lan', return_value=fake_found) as scan_mock, \
                mock.patch.dict(os.environ, {'LOCALAPPDATA': str(self.local)}), \
                mock.patch.object(sys, 'argv', ['dev.tuya_link', '--scan', '--scan-timeout', '0.5']), \
                mock.patch('builtins.print') as print_mock:
            tuya_link.main()
        scan_mock.assert_called_once_with(timeout=0.5)
        printed = '\n'.join(' '.join(str(x) for x in call.args) for call in print_mock.call_args_list)
        self.assertIn('bf-auto-1', printed)
        self.assertIn('192.168.1.77', printed)

        cfg = self.write_config('auto-ip.json', {
            'profile': 'tuya-switch-v1', 'device_id': 'bf-auto-1', 'ip_address': 'auto',
            'local_key': 'abcd1234efgh5678', 'label': 'Douille salon'})
        with mock.patch.object(t, 'scan_lan', return_value=fake_found), \
                mock.patch.dict(os.environ, {'LOCALAPPDATA': str(self.local)}), \
                mock.patch.object(sys, 'argv', ['dev.tuya_link', '--config', str(cfg), '--no-cloud', '--no-verify']):
            tuya_link.main()
        linked = self.linked()
        self.assertEqual(linked['ip'], '192.168.1.77')
        self.assertEqual(linked['version'], '3.3')
        self.assertEqual(linked['profile'], 'tuya-switch-v1')
        self.assertEqual(linked['label'], 'Douille salon')

    def test_handshake_warns_non_blocking_when_profile_dps_missing(self):
        cfg = self.write_config('switch-warn.json', {
            'profile': 'tuya-switch-v1', 'device_id': 'dev-sw-warn', 'ip_address': '127.0.0.20',
            'local_key': '1234567890abcdef', 'protocol_version': '3.3'})
        result = self.run_link(cfg, '--no-cloud')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('local handshake: OK, 1 DPs', result.stdout)
        self.assertIn('Warning:', result.stdout)
        self.assertIn('9', result.stdout)


class CliTuyaAndHaMqttTests(unittest.TestCase):

    def setUp(self):
        from src import cli
        if not hasattr(cli, '_load_ha_mqtt_bridge'):
            self.skipTest('ha_mqtt_bridge CLI helper is not part of this branch')

    def _parse(self, cli, argv):
        builder = getattr(cli, 'build_parser', None) or getattr(cli, 'make_parser', None)
        self.assertIsNotNone(builder, 'src.cli must expose build_parser or make_parser')
        return builder().parse_args(argv)

    def test_cli_tuya_and_ha_publish_mqtt_dry_run_without_sockets(self):
        import socket
        from src import cli

        links = [
            {
                'schema': 3,
                'profile': 'tuya-switch-v1',
                'device_id': 'bf-salon-01',
                'ip': '192.168.1.42',
                'local_key': 'secretkey1234567',
                'version': '3.3',
                'label': 'Douille Salon',
            },
            {
                'schema': 3,
                'profile': 'tuya-switch-v1',
                'device_id': 'bf-bureau-02',
                'ip': '192.168.1.43',
                'local_key': 'othersecret67890',
                'version': '3.3',
                'label': 'Lampe Bureau',
            },
        ]

        class FakeDevice:
            def __init__(self, link):
                self.link = link
                self.calls = []

            def set_reversible(self, key, value):
                self.calls.append((key, value))
                return {'ok': True, key: value}

        built = []

        def fake_build(link):
            d = FakeDevice(link)
            built.append(d)
            return d

        class FakeBridge:
            last_instance = None

            def __init__(self, devices=None, host='127.0.0.1', port=1883, username=None, password=None):
                self.devices = list(devices or [])
                self.host = host
                self.port = port
                self.username = username
                self.password = password
                self.published = False
                self.served = False
                FakeBridge.last_instance = self

            def discovery_configs(self):
                return [
                    {
                        'topic': f'homeassistant/switch/{d.link["device_id"]}/config',
                        'payload': {'name': d.link['label'], 'unique_id': d.link['device_id']},
                    }
                    for d in self.devices
                ]

            def publish_discovery(self):
                self.published = True
                return {'ok': True}

            def serve(self):
                self.served = True

        def _forbid_socket(*args, **kwargs):
            raise AssertionError('real socket must not be opened')

        fake_mod = type('FakeHaMqttMod', (), {
            'HaMqttBridge': FakeBridge,
            'build_tuya_device': staticmethod(fake_build),
        })

        with mock.patch.object(socket, 'socket', side_effect=_forbid_socket), \
                mock.patch.object(t, 'owner_links', return_value=links), \
                mock.patch.object(t, 'command', return_value={'ok': True}) as cmd_mock, \
                mock.patch.object(cli, '_load_ha_mqtt_bridge', return_value=(fake_mod, FakeBridge)), \
                mock.patch.object(cli, '_load_build_tuya_device', return_value=fake_build):

            # tuya list never exposes local_key
            args_list = self._parse(cli, ['tuya', 'list'])
            out_list = cli.cmd_tuya_list(args_list)
            self.assertEqual(out_list['count'], 2)
            dumped = json.dumps(out_list)
            self.assertIn('bf-salon-01', dumped)
            self.assertNotIn('secretkey1234567', dumped)
            self.assertNotIn('othersecret67890', dumped)
            self.assertNotIn('local_key', dumped)

            # tuya on resolves case-insensitive label
            args_on = self._parse(cli, ['tuya', 'on', 'douille salon'])
            out_on = cli.cmd_tuya_on(args_on)
            self.assertEqual(out_on['device_id'], 'bf-salon-01')
            self.assertEqual(out_on['action'], 'turn_on')
            cmd_mock.assert_called_with(links[0], 'turn_on')

            # tuya off resolves device_id prefix
            args_off = self._parse(cli, ['tuya', 'off', 'bf-bureau'])
            out_off = cli.cmd_tuya_off(args_off)
            self.assertEqual(out_off['device_id'], 'bf-bureau-02')
            self.assertEqual(out_off['action'], 'turn_off')
            cmd_mock.assert_called_with(links[1], 'turn_off')

            # tuya timer calls set_reversible('countdown_s', int(seconds))
            args_timer = self._parse(cli, ['tuya', 'timer', 'bf-salon-01', '120'])
            with mock.patch.object(t, 'set_reversible', None, create=True):
                out_timer = cli.cmd_tuya_timer(args_timer)
            self.assertEqual(out_timer['countdown_s'], 120)
            self.assertEqual(built[-1].calls, [('countdown_s', 120)])

            # ha publish-mqtt --dry-run prints configs without connecting or serving
            args_pub = self._parse(cli, ['ha', 'publish-mqtt', '--dry-run', '--host', '127.0.0.1', '--port', '1883'])
            out_pub = cli.cmd_ha_publish_mqtt(args_pub)
            self.assertTrue(out_pub['dry_run'])
            self.assertEqual(out_pub['devices'], 2)
            self.assertEqual(len(out_pub['configs']), 2)
            self.assertFalse(FakeBridge.last_instance.published)
            self.assertFalse(FakeBridge.last_instance.served)


if __name__ == '__main__':
    unittest.main()
