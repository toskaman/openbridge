"""Editions, offline Ed25519/HMAC license engine, and demo compatibility tests."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.runtime import edition
from src.runtime import license as ob_license


class Edition(unittest.TestCase):
    def test_clone_is_full_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(edition.current({}, Path(d) / 'EDITION'), 'full')
            self.assertTrue(edition.own_model_allowed({}, Path(d) / 'EDITION'))

    def test_marker_file_makes_demo(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'EDITION'
            marker.write_text('demo\n', encoding='utf-8')
            self.assertEqual(edition.current({}, marker), 'demo')
            self.assertFalse(edition.own_model_allowed({}, marker))

    def test_environment_wins_and_junk_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'EDITION'
            marker.write_text('demo', encoding='utf-8')
            self.assertEqual(edition.current({'OB_EDITION': 'full'}, marker), 'full')
            self.assertEqual(edition.current({'OB_EDITION': 'DEMO'}, Path(d) / 'none'), 'demo')
            self.assertEqual(edition.current({'OB_EDITION': 'unknown-tier'}, Path(d) / 'none'), 'full')
            for tier in ('community', 'pro', 'enterprise', 'oem'):
                self.assertEqual(edition.current({'OB_EDITION': tier}, Path(d) / 'none'), tier)
                self.assertTrue(edition.own_model_allowed({'OB_EDITION': tier}, Path(d) / 'none'))

    def test_describe_is_honest(self):
        info = edition.describe({'OB_EDITION': 'demo'})
        self.assertEqual(info['edition'], 'demo')
        self.assertIn('not included', info['models'])
        self.assertIn(edition.PUBLIC_MODEL, info['enable_public_model'])

    def test_entitlements_by_tier(self):
        demo = edition.entitlements(tier='demo')
        self.assertEqual(demo, {k: False for k in edition.ENTITLEMENT_KEYS})

        for local_tier in ('community', 'full'):
            rights = edition.entitlements(tier=local_tier)
            self.assertTrue(rights['own_model'])
            self.assertFalse(rights['cloud_relay'])
            self.assertFalse(rights['fleet_ota'])
            self.assertFalse(rights['rbac'])
            self.assertFalse(rights['siem_audit'])
            self.assertFalse(rights['oem_sdk'])

        pro = edition.entitlements(tier='pro')
        self.assertTrue(pro['own_model'])
        self.assertTrue(pro['cloud_relay'])
        self.assertTrue(pro['fleet_ota'])
        self.assertFalse(pro['rbac'])
        self.assertFalse(pro['siem_audit'])
        self.assertFalse(pro['oem_sdk'])

        ent = edition.entitlements(tier='enterprise')
        self.assertTrue(ent['rbac'])
        self.assertTrue(ent['siem_audit'])
        self.assertTrue(ent['fleet_ota'])
        self.assertTrue(ent['cloud_relay'])
        self.assertTrue(ent['own_model'])
        self.assertFalse(ent['oem_sdk'])

        oem = edition.entitlements(tier='oem')
        self.assertEqual(oem, {k: True for k in edition.ENTITLEMENT_KEYS})

    def test_active_license_wins_over_env_and_marker(self):
        secret = 'test-hmac-secret'
        payload = {
            'tier': 'enterprise',
            'features': ['rbac', 'siem_audit', 'fleet_ota', 'cloud_relay'],
            'max_nodes': 50,
            'exp': int(time.time()) + 3600,
            'customer_id': 'acme-corp',
            'license_id': 'lic-001',
        }
        token = ob_license.sign_license(payload, hmac_secret=secret)
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'EDITION'
            marker.write_text('demo', encoding='utf-8')
            env = {
                'OB_EDITION': 'demo',
                'OPENBRIDGE_DATA_DIR': d,
                'OPENBRIDGE_LICENSE_HMAC_SECRET': secret,
            }
            ob_license.activate_license(token, environ=env)
            self.assertEqual(edition.current(env, marker), 'enterprise')
            self.assertTrue(edition.own_model_allowed(env, marker))
            self.assertTrue(edition.entitlements(env, marker)['rbac'])


class LicenseEngine(unittest.TestCase):
    def _sample_payload(self, *, exp_offset=3600, tier='pro', features=None):
        return {
            'tier': tier,
            'features': ['cloud_relay', 'fleet_ota'] if features is None else features,
            'max_nodes': 12,
            'exp': int(time.time()) + exp_offset,
            'customer_id': 'cust-42',
            'license_id': 'lic-42',
        }

    @unittest.skipUnless(ob_license.HAS_CRYPTOGRAPHY, 'cryptography not installed')
    def test_ed25519_valid_tampered_wrong_key_and_expired(self):
        priv, pub = ob_license.generate_keypair()
        _, other_pub = ob_license.generate_keypair()

        token = ob_license.sign_license(self._sample_payload(), private_key_pem=priv)
        self.assertTrue(token.startswith('OB1.'))
        lic = ob_license.verify_license(token, public_key_pem=pub)
        self.assertEqual(lic.tier, 'pro')
        self.assertEqual(lic.features, ('cloud_relay', 'fleet_ota'))
        self.assertEqual(lic.max_nodes, 12)
        self.assertEqual(lic.customer_id, 'cust-42')
        self.assertEqual(lic.license_id, 'lic-42')
        self.assertEqual(lic.algorithm, 'ed25519')

        # Tampered payload
        prefix, payload_b64, sig_b64 = token.split('.')
        flipped = ('A' if payload_b64[0] != 'A' else 'B') + payload_b64[1:]
        with self.assertRaises(ob_license.LicenseError):
            ob_license.verify_license(f'{prefix}.{flipped}.{sig_b64}', public_key_pem=pub)

        # Tampered signature
        bad_sig = ('A' if sig_b64[0] != 'A' else 'B') + sig_b64[1:]
        with self.assertRaises(ob_license.LicenseError):
            ob_license.verify_license(f'{prefix}.{payload_b64}.{bad_sig}', public_key_pem=pub)

        # Wrong public key
        with self.assertRaises(ob_license.LicenseError):
            ob_license.verify_license(token, public_key_pem=other_pub)

        # Expired license
        expired = ob_license.sign_license(self._sample_payload(exp_offset=-10), private_key_pem=priv)
        with self.assertRaises(ob_license.LicenseError):
            ob_license.verify_license(expired, public_key_pem=pub)

    @unittest.skipUnless(ob_license.HAS_CRYPTOGRAPHY, 'cryptography not installed')
    def test_ed25519_store_activation_and_fail_closed(self):
        priv, pub = ob_license.generate_keypair()
        now = 1_800_000_000
        payload = self._sample_payload(tier='enterprise', features=['rbac', 'siem_audit'])
        payload['exp'] = now + 600
        token = ob_license.sign_license(payload, private_key_pem=priv)

        with tempfile.TemporaryDirectory() as d:
            store = Path(d) / 'custom.key'
            env = {
                'OPENBRIDGE_LICENSE_PATH': str(store),
                'OPENBRIDGE_LICENSE_PUBLIC_KEY': pub.decode('utf-8'),
            }
            activated = ob_license.activate_license(token, environ=env, now=now)
            self.assertEqual(activated.tier, 'enterprise')
            self.assertTrue(store.is_file())

            loaded = ob_license.current_license(environ=env, now=now)
            self.assertEqual(loaded, activated)
            self.assertTrue(ob_license.has_feature('rbac', environ=env, now=now))
            self.assertFalse(ob_license.has_feature('oem_sdk', environ=env, now=now))

            # Fail-closed once expired
            self.assertIsNone(ob_license.current_license(environ=env, now=now + 601))
            self.assertFalse(ob_license.has_feature('rbac', environ=env, now=now + 601))

            # Fail-closed if store file is tampered
            store.write_text(token + 'corrupt', encoding='utf-8')
            self.assertIsNone(ob_license.current_license(environ=env, now=now))
            self.assertFalse(ob_license.has_feature('rbac', environ=env, now=now))

    def test_hmac_fallback_activation_validation_and_fail_closed(self):
        secret = 'offline-fallback-secret'
        token = ob_license.sign_license(self._sample_payload(tier='oem', features=['oem_sdk']), hmac_secret=secret)
        lic = ob_license.verify_license(token, hmac_secret=secret)
        self.assertEqual(lic.algorithm, 'hmac-sha256')
        self.assertEqual(lic.tier, 'oem')

        with self.assertRaises(ob_license.LicenseError):
            ob_license.verify_license(token, hmac_secret='wrong-secret')

        with tempfile.TemporaryDirectory() as d:
            env = {'OPENBRIDGE_DATA_DIR': d, 'OPENBRIDGE_LICENSE_HMAC_SECRET': secret}
            # Activation rejects expired token and does not write file
            expired = ob_license.sign_license(self._sample_payload(exp_offset=-5), hmac_secret=secret)
            with self.assertRaises(ob_license.LicenseError):
                ob_license.activate_license(expired, environ=env)
            self.assertFalse((Path(d) / 'license.key').exists())

            # Valid activation writes OPENBRIDGE_DATA_DIR/license.key
            ob_license.activate_license(token, environ=env)
            self.assertTrue((Path(d) / 'license.key').is_file())
            self.assertTrue(ob_license.has_feature('oem_sdk', environ=env))
            self.assertFalse(ob_license.has_feature('rbac', environ=env))

            # Fail-closed when no verification key is provided
            self.assertIsNone(ob_license.current_license(environ={'OPENBRIDGE_DATA_DIR': d}))


class DemoEditionNeverUsesTheOwnModel(unittest.TestCase):
    def test_low_tier_is_the_public_model_only(self):
        from src.ai import own_model
        from src.runtime import command
        from src.runtime.nl_router import TIERS
        with mock.patch.dict('os.environ', {'OB_EDITION': 'demo'}):
            t = command._low(SimpleNamespace())
        self.assertEqual(t.model_id, TIERS['low'][0])
        self.assertNotEqual(t.model_id, own_model.MODEL_ID)

    def test_full_edition_tries_the_own_model_first(self):
        from src.ai import own_model
        from src.runtime import command
        with mock.patch.dict('os.environ', {'OB_EDITION': 'full'}):
            t = command._low(SimpleNamespace())
        ids = [getattr(x, 'model_id', None) for x in vars(t).values()]
        self.assertEqual(ids[0] if ids else None, own_model.MODEL_ID, vars(t))

    def test_preflight_skips_the_own_model(self):
        from src.ai import own_model
        from src.runtime import preflight
        with mock.patch.dict('os.environ', {'OB_EDITION': 'demo'}):
            rows = preflight.models(fetch=lambda url: (_ for _ in ()).throw(AssertionError('own model probed: ' + url))
                                    if ':11434/' in url else {'models': []})
        own = [r for r in rows if r['check'] == 'model:' + own_model.MODEL_ID]
        self.assertEqual(own[0]['status'], 'OPTIONAL_ABSENT')
        self.assertIn('demo edition', own[0]['detail'])


if __name__ == '__main__':
    unittest.main()
