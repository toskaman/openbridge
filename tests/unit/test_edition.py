"""Demo edition (public downloads): public models only, never OpenBridge's own trained command model."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.runtime import edition


class Edition(unittest.TestCase):
    def test_clone_is_full_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(edition.current({}, Path(d) / 'EDITION'), 'full')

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
            self.assertEqual(edition.current({'OB_EDITION': 'pro'}, Path(d) / 'none'), 'full')

    def test_describe_is_honest(self):
        info = edition.describe({'OB_EDITION': 'demo'})
        self.assertEqual(info['edition'], 'demo')
        self.assertIn('not included', info['models'])
        self.assertIn(edition.PUBLIC_MODEL, info['enable_public_model'])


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
