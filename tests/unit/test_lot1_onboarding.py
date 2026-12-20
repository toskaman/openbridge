import json
import os
from pathlib import Path

import pytest

from dev.tuya_link import _tuya_json_path
from src.adapters.tuya_local import _default_link_path
from src.fabric.guidance import tuya_error_guide
from src.runtime.paths import data_dir, is_system_profile


class TestRuntimePaths:
    def test_data_dir_uses_localappdata_by_default(self, monkeypatch, tmp_path):
        monkeypatch.delenv('OPENBRIDGE_DATA_DIR', raising=False)
        local_app_data = tmp_path / 'LocalAppData'
        monkeypatch.setenv('LOCALAPPDATA', str(local_app_data))

        assert data_dir() == local_app_data / 'OpenBridge'
        assert data_dir('CustomApp') == local_app_data / 'CustomApp'

    def test_data_dir_falls_back_to_home_local_share(self, monkeypatch):
        monkeypatch.delenv('OPENBRIDGE_DATA_DIR', raising=False)
        monkeypatch.delenv('LOCALAPPDATA', raising=False)

        assert data_dir() == Path.home() / '.local/share' / 'OpenBridge'

    def test_data_dir_honours_absolute_env_override(self, monkeypatch, tmp_path):
        override = tmp_path / 'custom_data'
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', str(override))
        monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'IgnoredLocalAppData'))

        assert data_dir() == override
        assert _default_link_path() == override / 'tuya.json'
        assert _tuya_json_path() == override / 'tuya.json'

    def test_data_dir_empty_env_uses_default(self, monkeypatch, tmp_path):
        local_app_data = tmp_path / 'LocalAppData'
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', '   ')
        monkeypatch.setenv('LOCALAPPDATA', str(local_app_data))

        assert data_dir() == local_app_data / 'OpenBridge'

    def test_default_link_path_preserves_explicit_path(self, monkeypatch, tmp_path):
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', 'relative/invalid')
        explicit = tmp_path / 'explicit_tuya.json'

        assert _default_link_path(explicit) == explicit

    @pytest.mark.parametrize('bad_value', [
        'relative/openbridge',
        './openbridge',
        '../openbridge',
        'openbridge',
    ])
    def test_data_dir_rejects_relative_env_path(self, monkeypatch, bad_value):
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', bad_value)

        with pytest.raises(ValueError):
            data_dir()

    def test_data_dir_rejects_parent_traversal_segment(self, monkeypatch, tmp_path):
        traversal = f'{tmp_path}{os.sep}..{os.sep}escape'
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', traversal)

        with pytest.raises(ValueError):
            data_dir()

    def test_is_system_profile_explicit_paths(self, tmp_path):
        assert is_system_profile(Path(r'C:\Windows\System32\config\systemprofile\AppData\Local\OpenBridge')) is True
        assert is_system_profile(Path(r'C:\Windows\SysWOW64\config\SystemProfile\AppData\Local\OpenBridge')) is True
        assert is_system_profile(tmp_path / 'OpenBridge') is False

    def test_is_system_profile_uses_data_dir_when_none(self, monkeypatch, tmp_path):
        sys_dir = tmp_path / 'config' / 'SystemProfile' / 'OpenBridge'
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', str(sys_dir))
        assert is_system_profile() is True

        user_dir = tmp_path / 'Users' / 'owner' / 'OpenBridge'
        monkeypatch.setenv('OPENBRIDGE_DATA_DIR', str(user_dir))
        assert is_system_profile() is False


class TestTuyaErrorGuide:
    @pytest.mark.parametrize('error_text', [
        'Err 901: network error',
        '[WinError 10054] An existing connection was forcibly closed',
        'ConnectionResetError: peer reset',
        'Network Error: Unable to Connect to device',
    ])
    def test_socket_busy_guide(self, error_text):
        result = tuya_error_guide(error_text)
        assert result is not None
        assert set(result.keys()) == {'code', 'title', 'steps', 'action'}
        assert result['code'] == 'tuya_socket_busy'
        assert any('6668' in step for step in result['steps'])

    @pytest.mark.parametrize('error_text', [
        'Err 904: payload error',
        "{'Err': '914', 'Error': 'Check device key or version'}",
        'TuyaInvalidKey: rejected local key',
    ])
    def test_key_invalid_guide(self, error_text):
        result = tuya_error_guide(error_text)
        assert result is not None
        assert set(result.keys()) == {'code', 'title', 'steps', 'action'}
        assert result['code'] == 'tuya_key_invalid'
        assert 'QR' in result['action']

    @pytest.mark.parametrize('error_text', [
        'Tuya cloud failed: code 28841002',
        'Your subscription has expired, please renew',
    ])
    def test_cloud_expired_guide(self, error_text):
        result = tuya_error_guide(error_text)
        assert result is not None
        assert set(result.keys()) == {'code', 'title', 'steps', 'action'}
        assert result['code'] == 'tuya_cloud_expired'
        assert 'QR' in result['action']

    @pytest.mark.parametrize('error_text', [
        '',
        '   ',
        'Unexpected timeout on unrelated adapter',
        None,
    ])
    def test_unknown_or_empty_returns_none(self, error_text):
        assert tuya_error_guide(error_text) is None

    @pytest.mark.parametrize('error_text,expected_code', [
        ("Err 901 local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_socket_busy'),
        ("TuyaInvalidKey 904 local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_key_invalid'),
        ("28841002 subscription has expired local_key=SECRETKEY1234567 user_code=eu123456789 payload={'raw':'leak'}", 'tuya_cloud_expired'),
    ])
    def test_never_leaks_secrets_or_raw_payload(self, error_text, expected_code):
        result = tuya_error_guide(error_text)
        assert result is not None
        assert result['code'] == expected_code
        serialized = json.dumps(result, ensure_ascii=False)
        for sensitive in ('SECRETKEY1234567', 'eu123456789', 'local_key', 'user_code', 'payload', 'leak'):
            assert sensitive not in serialized

    def test_returns_defensive_copy(self):
        first = tuya_error_guide('Err 901')
        assert first is not None
        first['steps'].append('mutated')
        second = tuya_error_guide('Err 901')
        assert second is not None
        assert 'mutated' not in second['steps']
