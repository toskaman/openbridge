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

    def run_link(self, config, *args, extra_env=None, fake_dir=None):
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join([str(fake_dir or self.fake), str(ROOT)])
        env['LOCALAPPDATA'] = str(self.local)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [sys.executable, '-m', 'dev.tuya_link', '--config', str(config), *args],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)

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


if __name__ == '__main__':
    unittest.main()
