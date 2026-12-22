"""Hermetic unit tests for Lot 2B backend improvements."""
from __future__ import annotations
import unittest
from unittest import mock
import os
import tempfile
import contextlib
from pathlib import Path

import http.client
import io
import json
import socket
import threading
import urllib.error
from types import SimpleNamespace


from src import server as server_mod
from src.ai import oracle as Oracle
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


@contextlib.contextmanager
def _live_server():
    srv = server_mod.create_server(port=0, fabric_salt='lot2b-hermetic-salt')
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=3)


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


# ---------------------------------------------------------------------------
# 1. Oracle warmup state transitions + warmup_status()
# ---------------------------------------------------------------------------

class TestLot2bBackend(unittest.TestCase):
    def setUp(self):
        self._mp = _MonkeyPatchShim()
        self.addCleanup(self._mp.undo)
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp_path = Path(self._tmpdir.name)

    def test_oracle_warmup_idle_warming_ready(self):
        monkeypatch = self._mp
        monkeypatch.setattr(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
        monkeypatch.setattr(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct')
        _reset_oracle_state('qwen2.5:7b-instruct')

        initial = Oracle.warmup_status()
        assert initial == {
            'state': 'IDLE',
            'model_id': 'qwen2.5:7b-instruct',
            'warmup_ms': None,
            'last_error': None,
            'updated_at': None,
        }
        # Defensive copy check: mutating returned dict must not affect module state.
        initial['state'] = 'MUTATED'
        assert Oracle.warmup_status()['state'] == 'IDLE'

        seen = {}

        def fake_post(url, payload, headers=None, timeout=5.0):
            seen['in_flight'] = Oracle.warmup_status()
            seen['url'] = url
            seen['payload'] = payload
            seen['timeout'] = timeout
            return {'done': True}

        monkeypatch.setattr(Oracle, '_http_post_json', fake_post)
        assert Oracle.warmup() is True
        assert seen['in_flight']['state'] == 'WARMING'
        assert seen['in_flight']['model_id'] == 'qwen2.5:7b-instruct'
        assert seen['timeout'] <= 5.0
        assert seen['payload']['model'] == 'qwen2.5:7b-instruct'

        ready = Oracle.warmup_status()
        assert ready['state'] == 'READY'
        assert ready['model_id'] == 'qwen2.5:7b-instruct'
        assert isinstance(ready['warmup_ms'], int) and ready['warmup_ms'] >= 0
        assert ready['last_error'] is None
        assert isinstance(ready['updated_at'], float)
        assert Oracle._WARMED is True



    def test_oracle_warmup_ollama_offline(self):
        monkeypatch = self._mp
        monkeypatch.setattr(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
        monkeypatch.setattr(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct')
        _reset_oracle_state('qwen2.5:7b-instruct')

        def fail_connect(*_a, **_kw):
            raise ConnectionRefusedError('connection refused')

        monkeypatch.setattr(Oracle, '_http_post_json', fail_connect)
        assert Oracle.warmup() is False

        st = Oracle.warmup_status()
        assert st['state'] == 'OLLAMA_OFFLINE'
        assert st['model_id'] == 'qwen2.5:7b-instruct'
        assert isinstance(st['warmup_ms'], int)
        assert st['last_error']
        assert isinstance(st['updated_at'], float)
        assert Oracle._WARMED is False



    def test_oracle_warmup_model_missing(self):
        monkeypatch = self._mp
        monkeypatch.setattr(Oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
        monkeypatch.setattr(Oracle, '_OLLAMA_MODEL', 'missing:7b')
        _reset_oracle_state('missing:7b')

        def fail_404(url, *_a, **_kw):
            raise urllib.error.HTTPError(
                url,
                404,
                'Not Found',
                hdrs={},
                fp=io.BytesIO(b'{"error":"model \'missing:7b\' not found"}'),
            )

        monkeypatch.setattr(Oracle, '_http_post_json', fail_404)
        assert Oracle.warmup() is False

        st = Oracle.warmup_status()
        assert st['state'] == 'MODEL_MISSING'
        assert st['model_id'] == 'missing:7b'
        assert 'not found' in (st['last_error'] or '').lower()
        assert Oracle._WARMED is False



    def test_oracle_warmup_refuses_non_loopback(self):
        monkeypatch = self._mp
        monkeypatch.setattr(Oracle, '_OLLAMA_URL', 'https://cloud.example.invalid/api/generate')
        monkeypatch.setattr(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct')
        _reset_oracle_state('qwen2.5:7b-instruct')

        called = False

        def boom(*_a, **_kw):
            nonlocal called
            called = True
            return {}

        monkeypatch.setattr(Oracle, '_http_post_json', boom)
        assert Oracle.warmup() is False
        assert called is False
        st = Oracle.warmup_status()
        assert st['state'] == 'OLLAMA_OFFLINE'
        assert 'non-loopback' in (st['last_error'] or '')


    # ---------------------------------------------------------------------------
    # 2. GET /api/model-status exposes additive intent_model without touching Ollama
    # ---------------------------------------------------------------------------


    def test_model_status_includes_intent_model_and_preserves_keys(self):
        with _live_server() as live_server:
            monkeypatch = self._mp
            monkeypatch.setattr(Oracle, '_OLLAMA_MODEL', 'qwen2.5:7b-instruct')
            _reset_oracle_state('qwen2.5:7b-instruct')
            Oracle._set_warmup_state(
                'READY',
                model_id='qwen2.5:7b-instruct',
                warmup_ms=42,
                last_error=None,
                updated_at=1700000000.0,
            )

            def no_network(*_a, **_kw):
                raise AssertionError('GET /api/model-status must not contact Ollama')

            monkeypatch.setattr(Oracle, '_http_post_json', no_network)

            status, body, _ = _http_request(live_server.server_port, 'GET', '/api/model-status')
            assert status == 200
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
                assert key in body
            assert body['cloud_inference_enabled'] is False
            assert body['paid_models_built_in'] is False
            assert body['intent_model'] == {
                'state': 'READY',
                'model_id': 'qwen2.5:7b-instruct',
                'warmup_ms': 42,
                'last_error': None,
                'updated_at': 1700000000.0,
            }


        # ---------------------------------------------------------------------------
        # 3. POST /api/v2/windows-bridge/toggle (CSRF, consent, Vault PSK, sealed, stop)
        # ---------------------------------------------------------------------------


    def test_windows_bridge_toggle_csrf_consent_sealed_and_stop(self):
        with _live_server() as live_server:
            monkeypatch = self._mp
            from src.adapters import windows_bridge as wb_mod
            from src.fabric import credential_vault, mdns

            vault_store: dict[str, str] = {}
            created: list[_FakeBridge] = []

            def fake_wb_factory(psk, bind_ip, port, require_sealed=True):
                inst = _FakeBridge(psk, bind_ip, port, require_sealed=require_sealed)
                created.append(inst)
                return inst

            monkeypatch.delenv('OPENBRIDGE_WINDOWS_PSK', raising=False)
            # Even if someone set OPENBRIDGE_ALLOW_PLAIN=1 in env, the API toggle must keep require_sealed=True.
            monkeypatch.setenv('OPENBRIDGE_ALLOW_PLAIN', '1')
            monkeypatch.setattr(credential_vault, 'Vault', _make_fake_vault_cls(vault_store))
            monkeypatch.setattr(wb_mod, 'WindowsBridge', fake_wb_factory)
            monkeypatch.setattr(mdns, 'lan_interface_ip', lambda *_a, **_kw: '192.168.1.50')
            monkeypatch.setattr(mdns, 'default_scope', lambda: 'lan')

            port = live_server.server_port
            origin = f'http://127.0.0.1:{port}'
            valid_headers = {'Origin': origin, 'X-CSRF-Token': live_server.csrf_token}

            # Missing CSRF/Origin -> 403
            st_no_csrf, _, _ = _http_request(
                port, 'POST', '/api/v2/windows-bridge/toggle', body={'enabled': True, 'consent': True}
            )
            assert st_no_csrf == 403

            # Missing or false consent -> 403, no Vault write, no bridge started
            for bad_body in ({'enabled': True}, {'enabled': True, 'consent': False}, {'enabled': True, 'consent': 'true'}):
                st_bad, _, _ = _http_request(
                    port, 'POST', '/api/v2/windows-bridge/toggle', headers=valid_headers, body=bad_body
                )
                assert st_bad in (400, 403)
            assert vault_store == {}
            assert created == []

            # Rejects attempts to pass allow_plain or require_sealed from API
            st_extra, _, _ = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True, 'require_sealed': False},
            )
            assert st_extra == 400
            assert created == []

            # Enable with explicit consent: generates PSK in Vault, enforces require_sealed=True, never leaks PSK
            st_on, body_on, raw_on = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True},
            )
            assert st_on == 200
            assert body_on == {
                'ok': True,
                'enabled': True,
                'psk_configured': True,
                'sealed': True,
                'port': 9876,
            }
            assert 'windows-bridge-psk' in vault_store
            stored_psk = vault_store['windows-bridge-psk']
            assert isinstance(stored_psk, str) and len(stored_psk) >= 32
            assert stored_psk not in raw_on
            assert len(created) == 1
            assert created[0].started is True
            assert created[0].require_sealed is True
            assert created[0].psk == stored_psk
            assert live_server.windows_bridge is created[0]

            # Idempotent enable: does not start a second bridge or overwrite Vault PSK
            st_on2, body_on2, raw_on2 = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': True, 'consent': True},
            )
            assert st_on2 == 200
            assert body_on2['enabled'] is True
            assert len(created) == 1
            assert vault_store['windows-bridge-psk'] == stored_psk
            assert stored_psk not in raw_on2

            # Stop with explicit consent: closes bridge cleanly
            st_off, body_off, raw_off = _http_request(
                port,
                'POST',
                '/api/v2/windows-bridge/toggle',
                headers=valid_headers,
                body={'enabled': False, 'consent': True},
            )
            assert st_off == 200
            assert body_off == {
                'ok': True,
                'enabled': False,
                'psk_configured': True,
                'sealed': True,
                'port': None,
            }
            assert created[0].closed is True
            assert live_server.windows_bridge is None
            assert stored_psk not in raw_off

            # Idempotent stop
            assert server_mod.stop_windows_bridge(live_server) is False


        # ---------------------------------------------------------------------------
        # 4. GET /api/v2/smarthome/probe (loopback-only, zero token leak)
        # ---------------------------------------------------------------------------


    def test_smarthome_probe_loopback_only_and_zero_token_leak(self):
        with _live_server() as live_server:
            monkeypatch = self._mp
            tmp_path = self.tmp_path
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

            monkeypatch.setattr(socket, 'create_connection', fake_connect)
            monkeypatch.setattr(server_mod, '_ha_config_path', lambda: tmp_path / 'home_assistant.json')

            # Case A: MQTT reachable, HA configured with secret token -> zero token/URL leak, reachable is null
            secret_token = 'eyJ_SUPER_SECRET_HA_TOKEN_DO_NOT_LEAK_987654'
            monkeypatch.setattr(
                ha_mod,
                'load_config',
                lambda: {'url': 'http://homeassistant.local:8123', 'token': secret_token},
            )

            st1, body1, raw1 = _http_request(live_server.server_port, 'GET', '/api/v2/smarthome/probe')
            assert st1 == 200
            assert body1 == {
                'ok': True,
                'mqtt_broker': {'reachable': True, 'host': '127.0.0.1', 'port': 1883},
                'home_assistant': {'configured': True, 'url_present': True, 'reachable': None},
            }
            assert secret_token not in raw1
            assert 'homeassistant.local' not in raw1
            assert probed == [(('127.0.0.1', 1883), 0.25)]

            # Case B: MQTT unreachable, HA unconfigured
            live_server.home_assistant = None
            monkeypatch.setattr(ha_mod, 'load_config', lambda: None)

            st2, body2, _ = _http_request(live_server.server_port, 'GET', '/api/v2/smarthome/probe')
            assert st2 == 200
            assert body2 == {
                'ok': True,
                'mqtt_broker': {'reachable': False, 'host': '127.0.0.1', 'port': 1883},
                'home_assistant': {'configured': False, 'url_present': False, 'reachable': None},
            }
            assert probed == [(('127.0.0.1', 1883), 0.25), (('127.0.0.1', 1883), 0.25)]

            # Case C: HA loaded directly as adapter on server (still zero token leak, zero network call)
            live_server.home_assistant = SimpleNamespace(url='http://127.0.0.1:8123', token=secret_token)
            st3, body3 = api_v2.get(live_server, '/api/v2/smarthome/probe', '')
            assert st3 == 200
            assert body3['home_assistant'] == {'configured': True, 'url_present': True, 'reachable': None}
            assert secret_token not in json.dumps(body3)

