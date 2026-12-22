"""Router tiers: explicit choice, auditable AUTO, no paid model built in, no silent local->remote switch."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from src.ai.glimmer import DEFAULT_SMART_MODEL, GLIMMER_ID, GlimmerBroker, resolve_ollama_endpoint
from src.ai.router import TIERS, ollama_endpoint, route, RoutingError
"""
====
<<<< SEARCH
    def test_reasons_never_carry_raw_user_text(self):
        decision = route('AUTO', task='intent', availability={'local_fast': True}, user_text='my secret lamp')
        for reason in decision['reasons']:
            self.assertNotIn('secret', reason)
====
    def test_reasons_never_carry_raw_user_text(self):
        decision = route('AUTO', task='intent', availability={'local_fast': True}, user_text='my secret lamp')
        for reason in decision['reasons']:
            self.assertNotIn('secret', reason)

"""

REMOTE = {'custom': True, 'custom_model': 'my-model', 'custom_execution': 'remote'}
LOCAL_CUSTOM = {'custom': True, 'custom_model': 'lmstudio-model', 'custom_execution': 'local'}


class RouterTests(unittest.TestCase):
    def test_tiers_are_the_documented_four_without_paid_cloud(self):
        self.assertEqual(sorted(TIERS), ['AUTO', 'CUSTOM', 'LOCAL-FAST', 'LOCAL-QUALITY'])
        self.assertFalse([t for t in TIERS if t.startswith('CLOUD')])

    def test_explicit_local_tier_needs_no_consent(self):
        decision = route('LOCAL-FAST', task='intent', availability={'local_fast': True})
        self.assertEqual(decision['model_id'], 'llama3.2:3b-instruct-q4_K_M')
        self.assertFalse(decision['needs_cloud_consent'])

    def test_explicit_custom_remote_requires_consent(self):
        decision = route('CUSTOM', task='plan', availability=REMOTE)
        self.assertEqual(decision['model_id'], 'my-model')
        self.assertTrue(decision['needs_cloud_consent'])
        self.assertTrue(decision['reasons'])

    def test_explicit_custom_on_this_pc_needs_no_consent(self):
        decision = route('CUSTOM', task='plan', availability=LOCAL_CUSTOM)
        self.assertFalse(decision['needs_cloud_consent'])

    def test_custom_tier_without_connected_ai_is_blocked_not_rerouted(self):
        with self.assertRaises(RoutingError) as ctx:
            route('CUSTOM', task='plan', availability={'custom': False, 'local_fast': True})
        self.assertIn('CUSTOM_PROVIDER_MISSING', str(ctx.exception))

    def test_paid_cloud_tiers_are_gone(self):
        for tier in ('CLOUD-HIGH', 'CLOUD-MAX'):
            with self.assertRaises(RoutingError):
                route(tier, task='plan', availability={'cloud': True})

    def test_explicit_local_never_silently_escalates(self):
        with self.assertRaises(RoutingError):
            route('LOCAL-QUALITY', task='plan', availability=dict(REMOTE, local_quality=False))

    def test_auto_prefers_local_and_logs_reasons(self):
        decision = route('AUTO', task='intent', availability=dict(REMOTE, local_fast=True))
        self.assertEqual(decision['tier'], 'LOCAL-FAST')
        self.assertTrue(decision['reasons'])
        self.assertFalse(decision['needs_cloud_consent'])

    def test_auto_complex_prefers_local_quality_then_connected_ai(self):
        decision = route('AUTO', task='orchestration', availability=dict(REMOTE, local_quality=True),
                         privacy='allow-cloud')
        self.assertEqual(decision['tier'], 'LOCAL-QUALITY')
        decision = route('AUTO', task='orchestration', availability=dict(REMOTE, local_fast=True),
                         privacy='allow-cloud')
        self.assertEqual(decision['tier'], 'CUSTOM')
        self.assertTrue(decision['needs_cloud_consent'])

    def test_auto_never_remote_without_privacy_opt_in(self):
        decision = route('AUTO', task='orchestration', availability=dict(REMOTE, local_fast=True),
                         privacy='local-only')
        self.assertTrue(decision['tier'].startswith('LOCAL'))
        with self.assertRaises(RoutingError):
            route('AUTO', task='orchestration', availability=REMOTE, privacy='local-only')

    def test_auto_may_use_a_connected_ai_running_on_this_pc_without_opt_in(self):
        decision = route('AUTO', task='intent', availability=LOCAL_CUSTOM, privacy='local-only')
        self.assertEqual(decision['tier'], 'CUSTOM')
        self.assertFalse(decision['needs_cloud_consent'])

    def test_unknown_tier_rejected(self):
        with self.assertRaises(RoutingError):
            route('CLOUD-ULTRA', task='intent', availability={})

    def test_reasons_never_carry_raw_user_text(self):
        decision = route('AUTO', task='intent', availability={'local_fast': True}, user_text='my secret lamp')
        for reason in decision['reasons']:
            self.assertNotIn('secret', reason)

    def test_local_quality_defaults_to_non_oom_slm_and_supports_env_overrides(self):
        self.assertEqual(DEFAULT_SMART_MODEL, 'qwen3:8b')
        # The Glimmer broker is deliberately pinned to the Meta 30b tier on its private
        # endpoint (glimmer.py); the LOCAL-QUALITY route default stays the non-OOM SLM above.
        self.assertEqual(GLIMMER_ID, 'muse-glimmer:30b-q4_K_M')
        with mock.patch.dict(os.environ, {}, clear=True):
            decision = route('LOCAL-QUALITY', task='planning', availability={'local_quality': True})
            self.assertEqual(decision['model_id'], 'qwen3:8b')
        with mock.patch.dict(os.environ, {'OB_SMART_MODEL': 'qwen2.5:7b'}, clear=True):
            decision = route('LOCAL-QUALITY', task='planning', availability={'local_quality': True})
            self.assertEqual(decision['model_id'], 'qwen2.5:7b')
        with mock.patch.dict(os.environ, {'OB_GLIMMER_MODEL': 'qwen2.5:14b'}, clear=True):
            decision = route('LOCAL-QUALITY', task='planning', availability={'local_quality': True})
            self.assertEqual(decision['model_id'], 'qwen2.5:14b')

    def test_unified_ollama_port_11434_and_env_overrides(self):
        self.assertEqual(resolve_ollama_endpoint({}), 'http://127.0.0.1:11434')
        self.assertEqual(ollama_endpoint({}), 'http://127.0.0.1:11434')
        self.assertEqual(GlimmerBroker.endpoint, 'http://127.0.0.1:11438')  # pinned private endpoint
        self.assertEqual(resolve_ollama_endpoint({'OB_OLLAMA_PORT': '11440'}), 'http://127.0.0.1:11440')
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': '127.0.0.1:11455'}), 'http://127.0.0.1:11455')
        self.assertEqual(resolve_ollama_endpoint({'OLLAMA_HOST': 'http://127.0.0.1:11456/'}), 'http://127.0.0.1:11456')

        manifest_path = Path(__file__).resolve().parents[2] / 'config' / 'runtime_models.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        tier_11437 = 0
        for entry in manifest['model_calls']:
            if entry['model_id'].startswith('muse-glimmer'):
                # Pinned Meta tier on its private endpoints (see glimmer.py); all other
                # entries stay on the unified Ollama port.
                self.assertIn(entry['endpoint'],
                              ('http://127.0.0.1:11438', 'http://127.0.0.1:11439/api/chat'), entry)
                continue
            if entry['endpoint'] == 'http://127.0.0.1:11437':
                # Deliberate pinned port for the NL-router low tier (nl_router.TIERS,
                # local_meta LOCAL_ENDPOINT) — not a legacy leftover; exactly one entry.
                self.assertEqual(entry['model_id'], 'llama3.2:3b-instruct-q4_K_M', entry)
                tier_11437 += 1
                continue
            self.assertTrue(entry['endpoint'].startswith('http://127.0.0.1:11434'), entry)
            for legacy_port in (':11437', ':11438', ':11439'):
                self.assertNotIn(legacy_port, entry['endpoint'])
        self.assertEqual(tier_11437, 1)
