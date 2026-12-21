"""Unit tests for native SVG Tuya QR pairing (src/adapters/tuya_qr.py) and api_v2 routes."""
import importlib.util
import json
import types
import unittest
from unittest import mock
import os
import tempfile
from pathlib import Path

from src.adapters import tuya_local, tuya_qr
from src.runtime import api_v2


class _MonkeyPatchShim:
    """Minimal monkeypatch stand-in so these tests run under plain `unittest discover` too."""

    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value=None, raising=True):
        patcher = mock.patch.object(target, name, value, create=not raising)
        patcher.start()
        self._undo.append(patcher.stop)

    def setenv(self, key, value):
        patcher = mock.patch.dict(os.environ, {key: value})
        patcher.start()
        self._undo.append(patcher.stop)

    def delenv(self, key, raising=True):
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        os.environ.pop(key, None)
        self._undo.append(patcher.stop)

    def undo(self):
        for stop in reversed(self._undo):
            stop()
        self._undo.clear()


def _make_fake_sharing_mods(
    *,
    qr_token='QR_TOKEN_12345',
    login_results=None,
    detail_devices=None,
):
    """Build mocked tuya_sharing submodules with zero network calls."""
    results_queue = list(login_results or [(False, {})])
    devices_payload = list(detail_devices or [])

    class FakeLoginControl:
        def qr_code(self, client_id, schema, user_code):
            assert client_id == tuya_qr.HA_CLIENT_ID
            assert schema == tuya_qr.HA_SCHEMA
            return {'success': True, 'result': {'qrcode': qr_token}}

        def login_result(self, token, client_id, user_code):
            assert token == qr_token
            if len(results_queue) > 1:
                return results_queue.pop(0)
            return results_queue[0]

    class FakeCustomerTokenInfo:
        def __init__(self, info):
            self.info = info

    class FakeCustomerApi:
        def __init__(self, token_info, client_id, user_code, endpoint):
            self.token_info = token_info
            self.client_id = client_id
            self.user_code = user_code
            self.endpoint = endpoint

        def get(self, path, params=None):
            if path == '/v1.0/m/life/ha/devices/detail':
                return {'success': True, 'result': devices_payload}
            return {'success': False, 'msg': f'unexpected path {path}'}

    user_mod = types.SimpleNamespace(LoginControl=FakeLoginControl)
    api_mod = types.SimpleNamespace(
        CustomerApi=FakeCustomerApi,
        CustomerTokenInfo=FakeCustomerTokenInfo,
    )
    const_mod = types.SimpleNamespace(URL_PATH=tuya_qr.HA_ENDPOINT)
    home_mod = types.SimpleNamespace(HomeRepository=None)
    return {
        'user': user_mod,
        'customerapi': api_mod,
        'const': const_mod,
        'home': home_mod,
    }


def _clean_sessions():
    tuya_qr.clear_qr_sessions()


class TestTuyaQr(unittest.TestCase):
    def setUp(self):
        self._mp = _MonkeyPatchShim()
        self.addCleanup(self._mp.undo)
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp_path = Path(self._tmpdir.name)
        tuya_qr.clear_qr_sessions()

    def tearDown(self):
        tuya_qr.clear_qr_sessions()

    def test_start_qr_session_generates_native_svg_and_hides_user_code(self):
        secret_user_code = 'eu171234567890SECRET'
        mods = _make_fake_sharing_mods(qr_token='TOK_ABC_999')

        res = tuya_qr.start_qr_session(
            secret_user_code,
            ttl_s=180,
            sharing_loader=lambda: mods,
        )

        assert isinstance(res['session_id'], str) and len(res['session_id']) >= 12
        assert res['expires_in_s'] == 180
        assert res['qr_svg'].startswith('<svg ')
        assert res['qr_svg'].endswith('</svg>')
        assert 'pairing_tip' in res and res['pairing_tip']
        serialized = json.dumps(res)
        assert secret_user_code not in serialized
        assert 'user_code' not in res
        assert 'local_key' not in res
        assert 'access_token' not in res



    def test_poll_qr_session_pending_then_linked_preserves_vacuum_and_hides_secrets(self):
        tmp_path = self.tmp_path
        link_file = tmp_path / 'tuya.json'
        vacuum_key = 'VACUUMKEY1234567'
        switch_key = 'SWITCHKEY1234567'
        access_token = 'SUPER_SECRET_ACCESS_TOKEN_XYZ'

        # Pre-seed an existing Tuya vacuum that must NEVER be overwritten
        tuya_local.upsert_link(
            {
                'profile': 'tuya-vacuum-v1',
                'device_id': 'vac_001',
                'ip': '192.168.1.50',
                'local_key': vacuum_key,
                'version': '3.4',
                'label': 'Robot Salon',
            },
            path=link_file,
        )

        mods = _make_fake_sharing_mods(
            login_results=[
                (False, {}),
                (True, {'access_token': access_token, 'endpoint': tuya_qr.HA_ENDPOINT}),
            ],
            detail_devices=[
                {
                    'id': 'vac_001',
                    'name': 'Robot Overwrite Attempt',
                    'category': 'cz',
                    'local_key': '0000000000000000',
                    'ip': '192.168.1.50',
                    'version': '3.3',
                },
                {
                    'id': 'sw_001',
                    'name': 'Prise Bureau',
                    'category': 'cz',
                    'local_key': switch_key,
                    'ip': '192.168.1.88',
                    'version': '3.1',
                },
            ],
        )

        def fake_scan():
            return [
                {'device_id': 'vac_001', 'ip': '192.168.1.50', 'version': '3.4'},
                {'device_id': 'sw_001', 'ip': '192.168.1.88', 'version': '3.1'},
            ]

        started = tuya_qr.start_qr_session(
            'euUSERCODE42',
            ttl_s=180,
            scan_fn=fake_scan,
            sharing_loader=lambda: mods,
        )
        sid = started['session_id']

        # First poll: pending
        pending = tuya_qr.poll_qr_session(sid, link_path=link_file)
        assert pending['status'] == 'pending'
        assert 'expires_in_s' in pending

        # Second poll: linked
        linked = tuya_qr.poll_qr_session(sid, link_path=link_file)
        assert linked['status'] == 'linked'
        assert linked['count'] == 1
        assert linked['devices'] == [
            {
                'device_id': 'sw_001',
                'label': 'Prise Bureau',
                'profile': 'tuya-switch-v1',
                'ip': '192.168.1.88',
                'version': '3.1',
            }
        ]
        serialized = json.dumps(linked)
        assert switch_key not in serialized
        assert vacuum_key not in serialized
        assert access_token not in serialized
        assert 'local_key' not in serialized
        assert 'access_token' not in serialized

        # Verify vacuum was preserved untouched and switch was persisted
        saved = {d['device_id']: d for d in tuya_local.owner_links(link_file)}
        assert set(saved) == {'vac_001', 'sw_001'}
        assert saved['vac_001']['profile'] == 'tuya-vacuum-v1'
        assert saved['vac_001']['local_key'] == vacuum_key
        assert saved['sw_001']['profile'] == 'tuya-switch-v1'
        assert saved['sw_001']['local_key'] == switch_key

        # Session must be purged immediately after linking
        after = tuya_qr.poll_qr_session(sid, link_path=link_file)
        assert after['status'] == 'not_found'



    def test_poll_qr_session_expired(self):
        monkeypatch = self._mp
        now = [1000.0]
        monkeypatch.setattr(tuya_qr.time, 'monotonic', lambda: now[0])
        mods = _make_fake_sharing_mods()

        started = tuya_qr.start_qr_session('euCODE', ttl_s=10, sharing_loader=lambda: mods)
        now[0] += 11.0

        res = tuya_qr.poll_qr_session(started['session_id'])
        assert res['status'] == 'expired'
        assert tuya_qr.poll_qr_session(started['session_id'])['status'] == 'not_found'



    def test_missing_dependency_error(self):
        monkeypatch = self._mp
        monkeypatch.setattr(importlib.util, 'find_spec', lambda name: None)
        with self.assertRaises(tuya_qr.MissingDependencyError) as _ctx:
            tuya_qr.start_qr_session('euCODE')
        assert _ctx.exception.code == 'MISSING_DEPENDENCY'



    def test_api_v2_tuya_qr_routes(self):
        monkeypatch = self._mp
        server = types.SimpleNamespace(tuya='cached_tuya', tuya_devices=['cached_dev'])

        # 400 on empty user_code
        status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': '   '})
        assert status == 400
        assert 'error' in body

        # 409 MISSING_DEPENDENCY when SDK is absent
        def raise_missing(_user_code):
            raise tuya_qr.MissingDependencyError('SDK absent')

        monkeypatch.setattr(tuya_qr, 'start_qr_session', raise_missing)
        status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': 'euCODE'})
        assert status == 409
        assert body['code'] == 'MISSING_DEPENDENCY'

        # 200 on qr-start
        monkeypatch.setattr(
            tuya_qr,
            'start_qr_session',
            lambda uc: {
                'session_id': 'sess_123',
                'qr_svg': '<svg></svg>',
                'expires_in_s': 180,
                'pairing_tip': tuya_qr.PAIRING_TIP,
            },
        )
        status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': 'euCODE'})
        assert status == 200
        assert body['ok'] is True
        assert body['session_id'] == 'sess_123'
        assert body['qr_svg'] == '<svg></svg>'

        # 400 on empty session_id for qr-poll
        status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': ''})
        assert status == 400

        # 200 pending does not invalidate cache
        monkeypatch.setattr(
            tuya_qr,
            'poll_qr_session',
            lambda sid: {'status': 'pending', 'expires_in_s': 120},
        )
        status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': 'sess_123'})
        assert status == 200
        assert body['status'] == 'pending'
        assert server.tuya == 'cached_tuya'
        assert server.tuya_devices == ['cached_dev']

        # 200 linked invalidates server.tuya and server.tuya_devices
        monkeypatch.setattr(
            tuya_qr,
            'poll_qr_session',
            lambda sid: {
                'status': 'linked',
                'count': 1,
                'devices': [{'device_id': 'sw_1', 'label': 'Lampe', 'profile': 'tuya-switch-v1', 'ip': '192.168.1.9', 'version': '3.3'}],
                'pairing_tip': tuya_qr.PAIRING_TIP,
            },
        )
        status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': 'sess_123'})
        assert status == 200
        assert body['status'] == 'linked'
        assert server.tuya is None
        assert server.tuya_devices is None

