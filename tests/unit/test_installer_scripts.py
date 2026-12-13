import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class LatestReleaseResolutionTest(unittest.TestCase):
    def test_installers_never_call_the_github_api_for_the_latest_release(self):
        # api.github.com answers 403 to shared runner addresses; the installers
        # follow the web redirect to /releases/latest instead (macos-15, v0.7.0).
        for rel in ('scripts/install/install.sh', 'scripts/install/install.ps1'):
            text = (ROOT / rel).read_text(encoding='utf-8')
            code = '\n'.join(line for line in text.splitlines() if not line.strip().startswith('#'))
            self.assertNotIn('api.github.com', code, rel)
            self.assertIn('releases/latest', code, rel)
