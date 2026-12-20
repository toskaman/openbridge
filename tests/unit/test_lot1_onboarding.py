import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dev.tuya_link import _tuya_json_path
from src.adapters.tuya_local import _default_link_path
from src.fabric.guidance import tuya_error_guide
from src.runtime.paths import data_dir, is_system_profile


class TestRuntimePaths(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_data_dir_uses_localappdata_by_default(self):
        local_app_data = self.tmp_path / 'LocalAppData'
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': str(local_app_data)}, clear=False):
            os.environ.pop('OPENBRIDGE_DATA_DIR', None)
            self.assertEqual(data_dir(), local_app_data / 'OpenBridge')
            self.assertEqual(data_dir('CustomApp'), local_app_data / 'CustomApp')

    def test_data_dir_falls_back_to_home_local_share(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('OPENBRIDGE_DATA_DIR', None)
            os.environ.pop('LOCALAPPDATA', None)
            self.assertEqual(data_dir(), Path.home() / '.local/share' / 'OpenBridge')

    def test_data_dir_honours_absolute_env_override(self):
        override = self.tmp_path / 'custom_data'
        with mock.patch.dict(os.environ, {
            'OPENBRIDGE_DATA_DIR': str(override),
            'LOCALAPPDATA': str(self.tmp_path / 'IgnoredLocalAppData'),
        }, clear=False):
            self.assertEqual(data_dir(), override)
            self.assertEqual(_default_link_path(), override / 'tuya.json')
            self.assertEqual(_tuya_json_path(), override / 'tuya.json')

    def test_data_dir_empty_env_uses_default(self):
        local_app_data = self.tmp_path / 'LocalAppData'
        with mock.patch.dict(os.environ, {
            'OPENBRIDGE_DATA_DIR': '   ',
            'LOCALAPPDATA': str(local_app_data),
        }, clear=False):
            self.assertEqual(data_dir(), local_app_data / 'OpenBridge')

    def test_default_link_path_preserves_explicit_path(self):
        with mock.patch.dict(os.environ, {'OPENBRIDGE_DATA_DIR': 'relative/invalid'}, clear=False):
            explicit = self.tmp_path / 'explicit_tuya.json'
            self.assertEqual(_default_link_path(explicit), explicit)

    def test_data_dir_rejects_relative_env_path(self):
        for bad_value in ('relative/openbridge', './openbridge', '../openbridge', 'openbridge'):
            with self.subTest(bad_value=bad_value):
                with mock.patch.dict(os.environ, {'OPENBRIDGE_DATA_DIR': bad_value}, clear=False):
                    with self.assertRaises(ValueError):
                        data_dir()

    def test_data_dir_rejects_parent_traversal_segment(self):
        traversal = f'{self.tmp_path}{os.sep}..{os.sep}escape'
        with mock.patch.dict(os.environ, {'OPENBRIDGE_DATA_DIR': traversal}, clear=False):
            with self.assertRaises(ValueError):
                data_dir()

    def test_is_system_profile_explicit_paths(self):
        self.assertTrue(is_system_profile(Path(r'C:\Windows\System32\config\systemprofile\AppData\Local\OpenBridge')))
        self.assertTrue(is_system_profile(Path(r'C:\Windows\SysWOW64\config\SystemProfile\AppData\Local\OpenBridge')))
        self.assertFalse(is_system_profile(self.tmp_path / 'OpenBridge'))

    def test_is_system_profile_uses_data_dir_when_none(self):
        sys_dir = self.tmp_path / 'config' / 'SystemProfile' / 'OpenBridge'
        with mock.patch.dict(os.environ, {'OPENBRIDGE_DATA_DIR': str(sys_dir)}, clear=False):
            self.assertTrue(is_system_profile())

        user_dir = self.tmp_path / 'Users' / 'owner' / 'OpenBridge'
        with mock.patch.dict(os.environ, {'OPENBRIDGE_DATA_DIR': str(user_dir)}, clear=False):
            self.assertFalse(is_system_profile())


class TestTuyaErrorGuide(unittest.TestCase):
    def test_socket_busy_guide(self):
        for error_text in (
            'Err 901: network error',
            '[WinError 10054] An existing connection was forcibly closed',
            'ConnectionResetError: peer reset',
            'Network Error: Unable to Connect to device',
        ):
            with self.subTest(error_text=error_text):
                result = tuya_error_guide(error_text)
                self.assertIsNotNone(result)
                self.assertEqual(set(result.keys()), {'code', 'title', 'steps', 'action'})
                self.assertEqual(result['code'], 'tuya_socket_busy')
                self.assertTrue(any('6668' in step for step in result['steps']))

    def test_key_invalid_guide(self):
        for error_text in (
            'Err 904: payload error',
            "{'Err': '914', 'Error': 'Check device key or version'}",
            'TuyaInvalidKey: rejected local key',
        ):
            with self.subTest(error_text=error_text):
                result = tuya_error_guide(error_text)
                self.assertIsNotNone(result)
                self.assertEqual(set(result.keys()), {'code', 'title', 'steps', 'action'})
                self.assertEqual(result['code'], 'tuya_key_invalid')
                self.assertIn('QR', result['action'])

    def test_cloud_expired_guide(self):
        for error_text in (
            'Tuya cloud failed: code 28841002',
            'Your subscription has expired, please renew',
        ):
            with self.subTest(error_text=error_text):
                result = tuya_error_guide(error_text)
                self.assertIsNotNone(result)
                self.assertEqual(set(result.keys()), {'code', 'title', 'steps', 'action'})
                self.assertEqual(result['code'], 'tuya_cloud_expired')
                self.assertIn('QR', result['action'])

    def test_unknown_or_empty_returns_none(self):
        for error_text in ('', '   ', 'Unexpected timeout on unrelated adapter', None):
            with self.subTest(error_text=error_text):
                self.assertIsNone(tuya_error_guide(error_text))

    def test_never_leaks_secrets_or_raw_payload(self):
        cases = (
            ("Err 901 local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_socket_busy'),
            ("TuyaInvalidKey 904 local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_key_invalid'),
            ("28841002 subscription has expired local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_cloud_expired'),
        )
        for error_text, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                result = tuya_error_guide(error_text)
                self.assertIsNotNone(result)
                self.assertEqual(result['code'], expected_code)
                serialized = json.dumps(result, ensure_ascii=False)
                for sensitive in ('SECRETKEY1234567', 'eu123456789', 'local_key', 'user_code', 'payload', 'leak'):
                    self.assertNotIn(sensitive, serialized)

    def test_returns_defensive_copy(self):
        first = tuya_error_guide('Err 901')
        self.assertIsNotNone(first)
        first['steps'].append('mutated')
        second = tuya_error_guide('Err 901')
        self.assertIsNotNone(second)
        self.assertNotIn('mutated', second['steps'])


if __name__ == '__main__':
    unittest.main()
