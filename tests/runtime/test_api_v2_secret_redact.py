from contextlib import contextmanager
import importlib
import inspect
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.runtime import api_v2, redact


def _find_providers_handler():
    for val in vars(api_v2).values():
        code = getattr(val, '__code__', None)
        if code and '/api/v2/ai/providers/activate' in code.co_consts:
            return val
    raise AssertionError('Could not find AI providers handler in runtime.api_v2')


@contextmanager
def _patch_cp(handler, fake_cp):
    if hasattr(api_v2, 'CP'):
        with mock.patch.object(api_v2, 'CP', fake_cp):
            yield
        return
    src = inspect.getsource(handler)
    m_from = re.search(r'from\s+([\w.]+)\s+import\s+(\w+)\s+as\s+CP\b', src)
    m_imp = re.search(r'import\s+([\w.]+)\s+as\s+CP\b', src)
    if m_from:
        mod_path, attr = m_from.group(1), m_from.group(2)
        target = f'{mod_path}{attr}' if mod_path.endswith('.') else f'{mod_path}.{attr}'
        try:
            cp_mod = importlib.import_module(target, package=api_v2.__package__)
        except ModuleNotFoundError:
            parent_mod = importlib.import_module(mod_path, package=api_v2.__package__)
            with mock.patch.object(parent_mod, attr, fake_cp):
                yield
            return
    elif m_imp:
        cp_mod = importlib.import_module(m_imp.group(1))
    else:
        raise AssertionError('Could not locate CP reference in runtime.api_v2')
    attrs = {name: getattr(fake_cp, name) for name in dir(fake_cp) if not name.startswith('_')}
    with mock.patch.multiple(cp_mod, create=True, **attrs):
        yield


def _invoke_providers(handler, path, body):
    sig = inspect.signature(handler)
    kwargs = {}
    known = {
        'method': 'POST' if body is not None else 'GET',
        'path': path,
        'query': {},
        'body': body,
    }
    for name, param in sig.parameters.items():
        if name in known:
            kwargs[name] = known[name]
        elif param.default is inspect.Parameter.empty and param.kind not in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            return handler(path, body)
    return handler(**kwargs)


class _FakeProviderError(Exception):
    pass


def _make_fake_cp():
    cp = SimpleNamespace()
    cp.ProviderError = _FakeProviderError
    cp.KINDS = ('openai', 'gemini')
    cp.load = mock.Mock(return_value={'active': 'p1', 'providers': []})
    cp.public_view = mock.Mock(side_effect=lambda e: dict(e))
    cp.validate = mock.Mock(side_effect=lambda e: dict(e))
    cp.store_key = mock.Mock()
    cp.add = mock.Mock()
    cp.set_active = mock.Mock()
    cp.get = mock.Mock(return_value={'name': 'p1', 'kind': 'openai'})
    cp.remove = mock.Mock(return_value=True)
    cp.execution = mock.Mock(return_value='cloud')
    cp.test = mock.Mock(return_value={'ok': True})
    return cp


class ApiV2SecretRedactionTests(unittest.TestCase):
    def setUp(self):
        self.handler = _find_providers_handler()

    def test_provider_test_redacts_secret_in_response_body(self):
        secret = 'sk-test-1234567890abcdef'
        cp = _make_fake_cp()
        cp.test.return_value = {
            'ok': False,
            'detail': f'invalid api key {secret}',
            'api_key': secret,
            'max_tokens': 512,
            'has_key': True,
        }
        with _patch_cp(self.handler, cp):
            status, payload = _invoke_providers(
                self.handler, '/api/v2/ai/providers/test', {'name': 'p1', 'consent': True}
            )
        self.assertEqual(status, 200)
        self.assertNotIn(secret, json.dumps(payload))
        self.assertNotIn('api_key', payload)
        self.assertIn('[REDACTED]', payload['detail'])
        self.assertEqual(payload['max_tokens'], 512)
        self.assertTrue(payload['has_key'])

    def test_provider_test_redacts_provider_error(self):
        secret = 'sk-test-1234567890abcdef'
        cp = _make_fake_cp()
        cp.test.side_effect = cp.ProviderError(f'rejected key {secret}')
        with _patch_cp(self.handler, cp):
            status, payload = _invoke_providers(
                self.handler, '/api/v2/ai/providers/test', {'name': 'p1', 'consent': True}
            )
        self.assertEqual(status, 400)
        self.assertNotIn(secret, payload['error'])
        self.assertIn('[REDACTED]', payload['error'])

    def test_provider_test_hides_unexpected_exception(self):
        leaked_key = 'AIzaSyDummyKey12345678901234567'
        cp = _make_fake_cp()
        cp.test.side_effect = RuntimeError(f'https://api.example.com/v1?key={leaked_key}')
        with _patch_cp(self.handler, cp):
            status, payload = _invoke_providers(
                self.handler, '/api/v2/ai/providers/test', {'name': 'p1', 'consent': True}
            )
        self.assertEqual(status, 500)
        self.assertEqual(payload, {'error': 'provider operation failed'})
        self.assertNotIn(leaked_key, json.dumps(payload))

    def test_provider_add_rejects_non_string_api_key(self):
        cp = _make_fake_cp()
        for bad_key in (12345, ['sk-test-1234567890abcdef'], {'k': 'v'}, True):
            with self.subTest(bad_key=bad_key):
                with _patch_cp(self.handler, cp):
                    status, payload = _invoke_providers(
                        self.handler,
                        '/api/v2/ai/providers',
                        {'name': 'p1', 'kind': 'openai', 'api_key': bad_key},
                    )
                self.assertEqual(status, 400)
                self.assertEqual(payload, {'error': 'api_key must be a string'})
                cp.store_key.assert_not_called()

    def test_scrub_secret_keys_keeps_benign_fields_and_masks_values(self):
        raw = {
            'max_tokens': 1024,
            'token_count': 42,
            'has_key': True,
            'has_token': False,
            'key_set': True,
            'api_key_env': 'OPENAI_API_KEY',
            'api_key': 'sk-test-1234567890abcdef',
            'access_token': 'tok-secret',
            'refresh_token': 'rtok-secret',
            'client_secret': 'csec',
            'authorization': 'Bearer topsecret123',
            'custom_api_key': 'raw',
            'message': (
                'Bearer tok_abc123 '
                'https://x.test/e?api_key=rawval '
                'sk-test-1234567890abcdef '
                'AIzaSyDummyKey12345678901234567 '
                'gsk_1234567890abcdef '
                'hf_1234567890abcdef'
            ),
        }
        cleaned = api_v2._scrub_secret_keys(raw)
        self.assertEqual(cleaned['max_tokens'], 1024)
        self.assertEqual(cleaned['token_count'], 42)
        self.assertTrue(cleaned['has_key'])
        self.assertFalse(cleaned['has_token'])
        self.assertTrue(cleaned['key_set'])
        self.assertEqual(cleaned['api_key_env'], 'OPENAI_API_KEY')
        for dropped in ('api_key', 'access_token', 'refresh_token', 'client_secret', 'authorization', 'custom_api_key'):
            self.assertNotIn(dropped, cleaned)
        for leaked in (
            'tok_abc123',
            'rawval',
            'sk-test-1234567890abcdef',
            'AIzaSyDummyKey12345678901234567',
            'gsk_1234567890abcdef',
            'hf_1234567890abcdef',
        ):
            self.assertNotIn(leaked, cleaned['message'])

    def test_redact_module_drops_secret_keys_and_masks_patterns(self):
        sample = {
            'api_key': 'raw-api-key',
            'access_token': 'raw-access-token',
            'refresh_token': 'raw-refresh-token',
            'client_secret': 'raw-client-secret',
            'authorization': 'Bearer raw-auth',
            'note': (
                'Header Bearer mySecretTok99 '
                'query ?api_key=querySecret99 '
                'sk-test-1234567890abcdef '
                'AIzaSyDummyKey12345678901234567'
            ),
            'count': 3,
        }
        prepared = redact.prepare(sample)
        text = prepared['payload'].decode('utf-8')
        data = json.loads(text)
        self.assertEqual(data['count'], 3)
        for dropped in ('api_key', 'access_token', 'refresh_token', 'client_secret', 'authorization'):
            self.assertNotIn(dropped, data)
        for leaked in (
            'mySecretTok99',
            'querySecret99',
            'sk-test-1234567890abcdef',
            'AIzaSyDummyKey12345678901234567',
        ):
            self.assertNotIn(leaked, text)

        hits = dict(redact.scan(
            'Bearer tok123456789 ?api_key=mykey sk-test-1234567890abcdef AIzaSyDummyKey12345678901234567'
        ))
        self.assertIn('bearer_token', hits)
        self.assertIn('query_secret', hits)
        self.assertIn('api_token', hits)


if __name__ == '__main__':
    unittest.main()
