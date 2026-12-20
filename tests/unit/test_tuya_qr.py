"""Unit tests for native SVG Tuya QR pairing (src/adapters/tuya_qr.py) and api_v2 routes."""
import importlib.util
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from src.adapters import tuya_local, tuya_qr
from src.runtime import api_v2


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

    return {
        'user': types.SimpleNamespace(LoginControl=FakeLoginControl),
        'customerapi': types.SimpleNamespace(
            CustomerApi=FakeCustomerApi,
            CustomerTokenInfo=FakeCustomerTokenInfo,
        ),
        'const': types.SimpleNamespace(URL_PATH=tuya_qr.HA_ENDPOINT),
        'home': types.SimpleNamespace(HomeRepository=None),
    }


class TestTuyaQr(unittest.TestCase):
    def setUp(self):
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

        self.assertIsInstance(res['session_id'], str)
        self.assertGreaterEqual(len(res['session_id']), 12)
        self.assertEqual(res['expires_in_s'], 180)
        self.assertTrue(res['qr_svg'].startswith('<svg '))
        self.assertTrue(res['qr_svg'].endswith('</svg>'))
        self.assertTrue(res.get('pairing_tip'))
        serialized = json.dumps(res)
        self.assertNotIn(secret_user_code, serialized)
        self.assertNotIn('user_code', res)
        self.assertNotIn('local_key', res)
        self.assertNotIn('access_token', res)

    def test_poll_qr_session_pending_then_linked_preserves_vacuum_and_hides_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            link_file = Path(td) / 'tuya.json'
            vacuum_key = 'VACUUMKEY1234567'
            switch_key = 'SWITCHKEY1234567'
            access_token = 'SUPER_SECRET_ACCESS_TOKEN_XYZ'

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

            pending = tuya_qr.poll_qr_session(sid, link_path=link_file)
            self.assertEqual(pending['status'], 'pending')
            self.assertIn('expires_in_s', pending)

            linked = tuya_qr.poll_qr_session(sid, link_path=link_file)
            self.assertEqual(linked['status'], 'linked')
            self.assertEqual(linked['count'], 1)
            self.assertEqual(linked['devices'], [
                {
                    'device_id': 'sw_001',
                    'label': 'Prise Bureau',
                    'profile': 'tuya-switch-v1',
                    'ip': '192.168.1.88',
                    'version': '3.1',
                }
            ])
            serialized = json.dumps(linked)
            for forbidden in (switch_key, vacuum_key, access_token, 'local_key', 'access_token'):
                self.assertNotIn(forbidden, serialized)

            saved = {d['device_id']: d for d in tuya_local.owner_links(link_file)}
            self.assertEqual(set(saved), {'vac_001', 'sw_001'})
            self.assertEqual(saved['vac_001']['profile'], 'tuya-vacuum-v1')
            self.assertEqual(saved['vac_001']['local_key'], vacuum_key)
            self.assertEqual(saved['sw_001']['profile'], 'tuya-switch-v1')
            self.assertEqual(saved['sw_001']['local_key'], switch_key)

            after = tuya_qr.poll_qr_session(sid, link_path=link_file)
            self.assertEqual(after['status'], 'not_found')

    def test_poll_qr_session_expired(self):
        now = [1000.0]
        mods = _make_fake_sharing_mods()
        with mock.patch.object(tuya_qr.time, 'monotonic', side_effect=lambda: now[0]):
            started = tuya_qr.start_qr_session('euCODE', ttl_s=10, sharing_loader=lambda: mods)
            now[0] += 11.0
            res = tuya_qr.poll_qr_session(started['session_id'])
            self.assertEqual(res['status'], 'expired')
            self.assertEqual(tuya_qr.poll_qr_session(started['session_id'])['status'], 'not_found')

    def test_missing_dependency_error(self):
        with mock.patch.object(importlib.util, 'find_spec', return_value=None):
            with self.assertRaises(tuya_qr.MissingDependencyError) as ctx:
                tuya_qr.start_qr_session('euCODE')
        self.assertEqual(ctx.exception.code, 'MISSING_DEPENDENCY')

    def test_api_v2_tuya_qr_routes(self):
        server = types.SimpleNamespace(tuya='cached_tuya', tuya_devices=['cached_dev'])

        status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': '   '})
        self.assertEqual(status, 400)
        self.assertIn('error', body)

        def raise_missing(_user_code):
            raise tuya_qr.MissingDependencyError('SDK absent')

        with mock.patch.object(tuya_qr, 'start_qr_session', side_effect=raise_missing):
            status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': 'euCODE'})
        self.assertEqual(status, 409)
        self.assertEqual(body['code'], 'MISSING_DEPENDENCY')

        with mock.patch.object(
            tuya_qr,
            'start_qr_session',
            return_value={
                'session_id': 'sess_123',
                'qr_svg': '<svg></svg>',
                'expires_in_s': 180,
                'pairing_tip': tuya_qr.PAIRING_TIP,
            },
        ):
            status, body = api_v2.post(server, '/api/v2/tuya/qr-start', {'user_code': 'euCODE'})
        self.assertEqual(status, 200)
        self.assertTrue(body['ok'])
        self.assertEqual(body['session_id'], 'sess_123')
        self.assertEqual(body['qr_svg'], '<svg></svg>')

        status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': ''})
        self.assertEqual(status, 400)

        with mock.patch.object(
            tuya_qr,
            'poll_qr_session',
            return_value={'status': 'pending', 'expires_in_s': 120},
        ):
            status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': 'sess_123'})
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'pending')
        self.assertEqual(server.tuya, 'cached_tuya')
        self.assertEqual(server.tuya_devices, ['cached_dev'])

        with mock.patch.object(
            tuya_qr,
            'poll_qr_session',
            return_value={
                'status': 'linked',
                'count': 1,
                'devices': [{'device_id': 'sw_1', 'label': 'Lampe', 'profile': 'tuya-switch-v1', 'ip': '192.168.1.9', 'version': '3.3'}],
                'pairing_tip': tuya_qr.PAIRING_TIP,
            },
        ):
            status, body = api_v2.post(server, '/api/v2/tuya/qr-poll', {'session_id': 'sess_123'})
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'linked')
        self.assertIsNone(server.tuya)
        self.assertIsNone(server.tuya_devices)


if __name__ == '__main__':
    unittest.main()
