"""Pure tests for src.ai.glimmer resolution helpers.

Only resolve_smart_model / resolve_ollama_endpoint are exercised, always with
an explicit env dict: no os.environ, socket, clock or network. GlimmerBroker
(and the import-time runtime sync) are deliberately out of scope.
resolve_smart_model had no test at all; resolve_ollama_endpoint had only four
cases in test_router.py, none of the precedence/blank branches below.
"""
import unittest

from src.ai.glimmer import (
    DEFAULT_OLLAMA_ENDPOINT,
    DEFAULT_OLLAMA_PORT,
    DEFAULT_SMART_MODEL,
    GLIMMER_DIGEST,
    RECOMMENDED_SMART_MODELS,
    resolve_ollama_endpoint,
    resolve_smart_model,
)


class ConstantsTests(unittest.TestCase):
    def test_documented_defaults(self):
        self.assertEqual(DEFAULT_SMART_MODEL, 'qwen3:8b')
        self.assertEqual(DEFAULT_OLLAMA_PORT, 11434)
        self.assertEqual(DEFAULT_OLLAMA_ENDPOINT, 'http://127.0.0.1:11434')
        self.assertIn(DEFAULT_SMART_MODEL, RECOMMENDED_SMART_MODELS)

    def test_digest_is_the_pinned_64_hex(self):
        self.assertEqual(len(GLIMMER_DIGEST), 64)
        self.assertTrue(all(c in '0123456789abcdef' for c in GLIMMER_DIGEST))


class ResolveSmartModelTests(unittest.TestCase):
    def test_default_when_env_empty(self):
        self.assertEqual(resolve_smart_model({}), 'qwen3:8b')

    def test_glimmer_override_used(self):
        self.assertEqual(resolve_smart_model({'OB_GLIMMER_MODEL': 'm2'}), 'm2')

    def test_smart_override_wins_over_glimmer(self):
        env = {'OB_SMART_MODEL': 'm1', 'OB_GLIMMER_MODEL': 'm2'}
        self.assertEqual(resolve_smart_model(env), 'm1')

    def test_value_is_stripped(self):
        self.assertEqual(resolve_smart_model({'OB_SMART_MODEL': '  m1  '}), 'm1')

    def test_blank_smart_falls_through_to_glimmer(self):
        env = {'OB_SMART_MODEL': '   ', 'OB_GLIMMER_MODEL': 'm2'}
        self.assertEqual(resolve_smart_model(env), 'm2')

    def test_both_blank_fall_back_to_default(self):
        env = {'OB_SMART_MODEL': '', 'OB_GLIMMER_MODEL': '  '}
        self.assertEqual(resolve_smart_model(env), 'qwen3:8b')

    def test_none_value_falls_back_to_default(self):
        self.assertEqual(resolve_smart_model({'OB_SMART_MODEL': None}), 'qwen3:8b')


class ResolveOllamaEndpointTests(unittest.TestCase):
    def test_default_when_env_empty(self):
        self.assertEqual(resolve_ollama_endpoint({}), 'http://127.0.0.1:11434')

    def test_explicit_endpoint_wins_over_host_and_port(self):
        env = {'OB_OLLAMA_ENDPOINT': 'http://h:9', 'OLLAMA_HOST': 'x', 'OB_OLLAMA_PORT': '1'}
        self.assertEqual(resolve_ollama_endpoint(env), 'http://h:9')

    def test_explicit_endpoint_trailing_slashes_stripped(self):
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_ENDPOINT': 'http://h:9///'}), 'http://h:9')

    def test_blank_explicit_falls_through_to_host(self):
        env = {'OB_OLLAMA_ENDPOINT': '  ', 'OLLAMA_HOST': 'myhost'}
        self.assertEqual(resolve_ollama_endpoint(env), 'http://myhost:11434')

    def test_host_without_port_gets_default_port(self):
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': 'myhost'}), 'http://myhost:11434')

    def test_host_with_port_kept(self):
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': 'myhost:9999'}), 'http://myhost:9999')

    def test_host_leading_colon_means_loopback(self):
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': ':11455'}), 'http://127.0.0.1:11455')

    def test_host_with_scheme_kept_and_slash_stripped(self):
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': 'https://myhost:9999/'}), 'https://myhost:9999')
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': 'http://myhost/'}), 'http://myhost')

    def test_host_whitespace_stripped(self):
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': '  myhost  '}), 'http://myhost:11434')

    def test_host_wins_over_port_env(self):
        env = {'OLLAMA_HOST': 'myhost', 'OB_OLLAMA_PORT': '11440'}
        self.assertEqual(resolve_ollama_endpoint(env), 'http://myhost:11434')

    def test_blank_host_falls_through_to_port(self):
        env = {'OLLAMA_HOST': ' ', 'OB_OLLAMA_PORT': '11440'}
        self.assertEqual(resolve_ollama_endpoint(env), 'http://127.0.0.1:11440')

    def test_port_env_used_when_no_host(self):
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': '11440'}), 'http://127.0.0.1:11440')

    def test_port_env_whitespace_stripped(self):
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': ' 11440 '}), 'http://127.0.0.1:11440')

    def test_non_digit_port_falls_back_to_default(self):
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': 'abc'}), 'http://127.0.0.1:11434')
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': '11x40'}), 'http://127.0.0.1:11434')
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': ''}), 'http://127.0.0.1:11434')


if __name__ == '__main__':
    unittest.main()
