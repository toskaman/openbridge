"""Hermetic unit tests for Lot 2B backend improvements (stdlib unittest)."""
from __future__ import annotations

import http.client
import io
import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src import server as server_mod
from src.ai import oracle as Oracle
from src.runtime import api_v2


def _reset_oracle_state(model_id: str = 'qwen2.5:7b-instruct') -> None:
    Oracle._WARMED = False
    Oracle._set_warmup_state(
        'IDLE',
        model_id=model_id,
        warmup_ms=None,
        last_error=None,
        updated_at=None,
    )


def _http_request(port: int, method: str, path: str, *, headers=None, body=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        hdrs = {'Host': f'127.0.0.1:{port}'}
        if headers:
            hdrs.update(headers)
        payload = None
        if body is not None:
            payload = json.dumps(body).encode('utf-8')
            hdrs.setdefault('Content-Type', 'application/json')
            hdrs['Content-Length'] = str(len(payload))
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read().decode('utf-8')
        return resp.status, json.loads(raw), raw
    finally:
        conn.close()


class _FakeSocketCtx:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _FakeBridge:
    def __init__(self, psk, bind_ip, port, *, require_sealed=True):
        self.psk = psk
        self.bind_ip = bind_ip
        self.port = port
        self.require_sealed = require_sealed
        self.started = False
        self.closed = False

    def start(self):
        self.started = True
        return self

    def close(self):
        self.closed = True


def _make_fake_vault_cls(backing: dict):
    class FakeVault:
        def get(self, key):
            return backing.get(key)

        def set(self, key, value):
            backing[key] = value

        def delete(self, key):
            backing.pop(key, None)

    return FakeVault


class TestOracleWarmup(unittest.TestCase):
    def test_oracle_warmup_idle_warming_ready(self):
        seen = {}

        def fake_post(url, payload, headers=None, timeout=5.0):
            seen['in_flight'] = Oracle.warmup_status()
            seen['url'] = url
            seen['payload'] = payload
            seen['timeout'] = timeout
            return {'done': True}

        with mock.patch.object(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate'), \
                mock.patch.object(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct'), \
                mock.patch.object(Oracle, '_http_post_json', side_effect=fake_post):
            _reset_oracle_state('qwen2.5:7b-instruct')
            initial = Oracle.warmup_status()
            self.assertEqual(initial, {
                'state': 'IDLE',
                'model_id': 'qwen2.5:7b-instruct',
                'warmup_ms': None,
                'last_error': None,
                'updated_at': None,
            })
            initial['state'] = 'MUTATED'
            self.assertEqual(Oracle.warmup_status()['state'], 'IDLE')

            self.assertTrue(Oracle.warmup())
            self.assertEqual(seen['in_flight']['state'], 'WARMING')
            self.assertEqual(seen['in_flight']['model_id'], 'qwen2.5:7b-instruct')
            self.assertLessEqual(seen['timeout'], 5.0)
            self.assertEqual(seen['payload']['model'], 'qwen2.5:7b-instruct')

            ready = Oracle.warmup_status()
            self.assertEqual(ready['state'], 'READY')
            self.assertEqual(ready['model_id'], 'qwen2.5:7b-instruct')
            self.assertIsInstance(ready['warmup_ms'], int)
            self.assertGreaterEqual(ready['warmup_ms'], 0)
            self.assertIsNone(ready['last_error'])
            self.assertIsInstance(ready['updated_at'], float)
            self.assertTrue(Oracle._WARMED)

    def test_oracle_warmup_ollama_offline(self):
        with mock.patch.object(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate'), \
                mock.patch.object(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct'), \
                mock.patch.object(Oracle, '_http_post_json', side_effect=ConnectionRefusedError('connection refused')):
            _reset_oracle_state('qwen2.5:7b-instruct')
            self.assertFalse(Oracle.warmup())
            st = Oracle.warmup_status()
            self.assertEqual(st['state'], 'OLLAMA_OFFLINE')
            self.assertEqual(st['model_id'], 'qwen2.5:7b-instruct')
            self.assertIsInstance(st['warmup_ms'], int)
            self.assertTrue(st['last_error'])
            self.assertIsInstance(st['updated_at'], float)
            self.assertFalse(Oracle._WARMED)

    def test_oracle_warmup_model_missing(self):
        def fail_404(url, *_a, **_kw):
            raise urllib.error.HTTPError(
                url,
                404,
                'Not Found',
                hdrs={},
                fp=io.BytesIO(b'{"error":"model \'missing:7b\' not found"}'),
            )

        with mock.patch.object(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate'), \
                mock.patch.object(Oracle, '_OLLAMA_MODEL', 'missing:7b'), \
                mock.patch.object(Oracle, '_http_post_json', side_effect=fail_404):
            _reset_oracle_state('missing:7b')
            self.assertFalse(Oracle.warmup())
            st = Oracle.warmup_status()
            self.assertEqual(st['state'], 'MODEL_MISSING')
            self.assertEqual(st['model_id'], 'missing:7b')
            self.assertIn('not found', (st['last_error'] or '').lower())
            self.assertFalse(Oracle._WARMED)

    def test_oracle_warmup_refuses_non_loopback(self):
        called = [False]

        def boom(*_a, **_kw):
            called[0] = True
            return {}

        with mock.patch.object(Oracle, '_OLLAMA_URL', 'https://cloud.example.invalid/api/generate'), \
                mock.patch.object(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct'), \
                mock.patch.object(Oracle, '_http_post_json', side_effect=boom):
            _reset_oracle_state('qwen2.5:7b-instruct')
            self.assertFalse(Oracle.warmup())
            self.assertFalse(called[0])
            st = Oracle.warmup_status()
            self.assertEqual(st['state'], 'OLLAMA_OFFLINE')
            self.assertIn('non-loopback', (st['last_error'] or ''))


class TestLot2bServerRoutes(unittest.TestCase):
    def setUp(self):
        self.live_server = server_mod.create_server(port=0, fabric_salt='lot2b-hermetic-salt')
        self._thread = threading.Thread(target=self.live_server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self):
        self.live_server.shutdown()
        self.live_server.server_close()
        self._thread.join(timeout=3)

    def test_model_status_includes_intent_model_and_preserves_keys(self):
        def no_network(*_a, **_kw):
            raise AssertionError('GET /api/model-status must not contact Ollama')

        with mock.patch.object(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct'), \
                mock.patch.object(Oracle, '_http_post_json', side_effect=no_network):
            _reset_oracle_state('qwen2.5:7b-instruct')
            Oracle._set_warmup_state(
                'READY',
                model_id='qwen2.5:7b-instruct',
                warmup_ms=42,
                last_error=None,
                updated_at=1700000000.0,
            )
            status, body, _ = _http_request(self.live_server.server_port, 'GET', '/api/model-status')

        self.assertEqual(status, 200)
        for key in (
            'cloud_inference_enabled',
            'paid_models_built_in',
            'inference_available',
            'inference_mode',
            'model_id',
            'status',
            'detail',
            'agent_enabled',
            'connected_ai',
            'intent_model',
        ):
            self.assertIn(key, body)
        self.assertFalse(body['cloud_inference_enabled'])
        self.assertFalse(body['paid_models_built_in'])
        self.assertEqual(body['intent_model'], {
            'state': 'READY',
            'model_id': 'qwen2.5:7b-instruct',
            'warmup_ms': 42,
            'last_error': None,
            'updated_at': 1700000000.0,
        })

    def test_windows_bridge_toggle_csrf_consent_sealed_and_stop(self):
        from src.adapters import windows_bridge as wb_mod
        from src.fabric import credential_vault, mdns

        vault_store: dict[str, str] = {}
        created: list[_FakeBridge] = []

        def fake_wb_factory(psk, bind_ip, port, require_sealed=True):
            inst = _FakeBridge(psk, bind_ip, port, require_sealed=require_sealed)
            created.append(inst)
            return inst

        with mock.patch.dict(os.environ, {'OPENBRIDGE_ALLOW_PLAIN': '1'}, clear=False), \
                mock.patch.object(credential_vault, 'Vault', _make_fake_vault_cls(vault_store)), \
                mock.patch.object(wb_mod, 'WindowsBridge', fake_wb_factory), \
                mock.patch.object(mdns, 'lan_interface_ip', lambda *_a, **_kw: '192.168.1.50'), \
                mock.patch.object(mdns, 'default_scope', lambda: 'lan'):
            os.environ.pop('OPENBRIDGE_WINDOWS_PSK', None)
            port = self.live_server.server_port
            origin = f'http://127.0.0.1:{port}'
            valid_headers = {'Origin': origin, 'X-CSRF-Token': self.live_server.csrf_token}

            st_no_csrf, _, _ = _http_request(
                port, 'POST', '/api/v2/windows-bridge/toggle', body={'enabled': True, 'consent': True}
            )
            self.assertEqual(st_no_csrf, 403)

            for bad_body in ({'enabled': True}, {'enabled': True, 'consent': False}, {'enabled': True, 'consent': 'true'}):
                st_bad, _, _ = _http_request(
                    port, 'POST', '/api/v2/windows-bridge/toggle', headers=valid_headers, body=bad_body
                )
                self.assertIn(st_bad, (400, 403))
            self.assertEqual(vault_store, {})
            self.assertEqual(created, [])

            st_extra, _, _ = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True, 'require_sealed': False},
            )
            self.assertEqual(st_extra, 400)
            self.assertEqual(created, [])

            st_on, body_on, raw_on = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True},
            )
            self.assertEqual(st_on, 200)
            self.assertEqual(body_on, {
                'ok': True,
                'enabled': True,
                'psk_configured': True,
                'sealed': True,
                'port': 9876,
            })
            self.assertIn('windows-bridge-psk', vault_store)
            stored_psk = vault_store['windows-bridge-psk']
            self.assertIsInstance(stored_psk, str)
            self.assertGreaterEqual(len(stored_psk), 32)
            self.assertNotIn(stored_psk, raw_on)
            self.assertEqual(len(created), 1)
            self.assertTrue(created[0].started)
            self.assertTrue(created[0].require_sealed)
            self.assertEqual(created[0].psk, stored_psk)
            self.assertIs(self.live_server.windows_bridge, created[0])

            st_on2, body_on2, raw_on2 = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True},
            )
            self.assertEqual(st_on2, 200)
            self.assertTrue(body_on2['enabled'])
            self.assertEqual(len(created), 1)
            self.assertEqual(vault_store['windows-bridge-psk'], stored_psk)
            self.assertNotIn(stored_psk, raw_on2)

            st_off, body_off, raw_off = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': False, 'consent': True},
            )
            self.assertEqual(st_off, 200)
            self.assertEqual(body_off, {
                'ok': True,
                'enabled': False,
                'psk_configured': True,
                'sealed': True,
                'port': None,
            })
            self.assertTrue(created[0].closed)
            self.assertIsNone(self.live_server.windows_bridge)
            self.assertNotIn(stored_psk, raw_off)
            self.assertFalse(server_mod.stop_windows_bridge(self.live_server))

    def test_smarthome_probe_loopback_only_and_zero_token_leak(self):
        from src.adapters import home_assistant as ha_mod

        probed = []
        real_connect = socket.create_connection

        def fake_connect(addr, timeout=None, *args, **kwargs):
            if addr != ('127.0.0.1', 1883):
                return real_connect(addr, timeout, *args, **kwargs)
            probed.append((addr, timeout))
            if len(probed) == 1:
                return _FakeSocketCtx()
            raise ConnectionRefusedError('closed')

        secret_token = 'eyJ_SUPER_SECRET_HA_TOKEN_DO_NOT_LEAK_987654'
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(socket, 'create_connection', side_effect=fake_connect), \
                mock.patch.object(server_mod, '_ha_config_path', return_value=Path(td) / 'home_assistant.json'):
            with mock.patch.object(ha_mod, 'load_config', return_value={'url': 'http://homeassistant.local:8123', 'token': secret_token}):
                st1, body1, raw1 = _http_request(self.live_server.server_port, 'GET', '/api/v2/smarthome/probe')
            self.assertEqual(st1, 200)
            self.assertEqual(body1, {
                'ok': True,
                'mqtt_broker': {'reachable': True, 'host': '127.0.0.1', 'port': 1883},
                'home_assistant': {'configured': True, 'url_present': True, 'reachable': None},
            })
            self.assertNotIn(secret_token, raw1)
            self.assertNotIn('homeassistant.local', raw1)
            self.assertEqual(probed, [(('127.0.0.1', 1883), 0.25)])

            self.live_server.home_assistant = None
            with mock.patch.object(ha_mod, 'load_config', return_value=None):
                st2, body2, _ = _http_request(self.live_server.server_port, 'GET', '/api/v2/smarthome/probe')
            self.assertEqual(st2, 200)
            self.assertEqual(body2, {
                'ok': True,
                'mqtt_broker': {'reachable': False, 'host': '127.0.0.1', 'port': 1883},
                'home_assistant': {'configured': False, 'url_present': False, 'reachable': None},
            })
            self.assertEqual(probed, [(('127.0.0.1', 1883), 0.25), (('127.0.0.1', 1883), 0.25)])

            self.live_server.home_assistant = SimpleNamespace(url='http://127.0.0.1:8123', token=secret_token)
            st3, body3 = api_v2.get(self.live_server, '/api/v2/smarthome/probe', '')
            self.assertEqual(st3, 200)
            self.assertEqual(body3['home_assistant'], {'configured': True, 'url_present': True, 'reachable': None})
            self.assertNotIn(secret_token, json.dumps(body3))


if __name__ == '__main__':
    unittest.main()
