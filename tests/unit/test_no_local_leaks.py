import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SELF = 'tests/unit/test_no_local_leaks.py'
EXTENSIONS = {'.py', '.md', '.txt', '.ps1', '.sh', '.yml', '.yaml', '.json', '.toml', '.log'}
PATTERNS = {
    'local-path': re.compile(r'[A-Za-z]:\\Users\\'),
    'secret': re.compile(r'BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY'
                         r'|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}'),
}
# Burn-down allowlist: tracked files already known to contain a local path.
# Entries must still violate (checked below), so cleaning a file forces removing
# its line here. Secrets are never allowlisted.
ALLOWLIST = frozenset({
    'dev/relay_forge_real.py',
    'dev/tv_relay_forge.py',
    'docs/evidence/nightly-soak-08dec/cycle-000-full.log',
    'docs/evidence/nightly-soak-08dec/cycle-012-full-failure.log',
    'docs/evidence/nightly-soak-08dec/isolated-rerun.log',
    'docs/evidence/v4/aead1/hw_aead_driver.py',
    'docs/evidence/v4/durable-relays/hw_durable_driver.py',
    'docs/evidence/v4/hw_state_audio_driver.py',
    'docs/evidence/v4/ui-v2/hw_ui_v2_driver.py',
    'docs/evidence/v4/workflow/hw_workflow_driver.py',
    'docs/jury/VIDEO_BUILD.md',
    'docs/partners/airgradient_one/logs/01-coverage/baseline_final.txt',
    'docs/partners/airgradient_one/logs/01-coverage/baseline_run.txt',
    'docs/partners/airgradient_one/logs/01-coverage/collect.txt',
    'docs/partners/airgradient_one/logs/01-coverage/combined_run.txt',
    'docs/partners/airgradient_one/logs/01-coverage/coverage_ag_run.txt',
    'docs/partners/airgradient_one/logs/01-coverage/coverage_newonly_run.txt',
    'docs/partners/airgradient_one/logs/01-coverage/coverage_suite_partial_74c8aac.txt',
    'docs/partners/airgradient_one/logs/01-coverage/coverage_withnew_run.txt',
    'docs/partners/airgradient_one/logs/01-coverage/newtests_final.txt',
    'docs/partners/airgradient_one/logs/01-coverage/newtests_run.txt',
    'docs/partners/airgradient_one/logs/02-adapter/baseline_suite.txt',
    'docs/partners/airgradient_one/logs/03-mqtt/00_baseline_mqtt_tests.txt',
    'docs/partners/airgradient_one/logs/03-mqtt/00_baseline_seven_file_suite.txt',
    'docs/partners/airgradient_one/logs/03-mqtt/01_baseline_mqtt_suite.txt',
    'docs/partners/airgradient_one/logs/03-mqtt/02_audit_tests_full.txt',
    'docs/partners/airgradient_one/logs/03-mqtt/04_new_tests_final.txt',
    'docs/partners/airgradient_one/logs/04-homeassistant/after_suite_run.txt',
    'docs/partners/airgradient_one/logs/04-homeassistant/audit_tests_only.txt',
    'docs/partners/airgradient_one/logs/04-homeassistant/baseline_suite.txt',
    'docs/partners/airgradient_one/logs/04-homeassistant/coverage_baseline_run.txt',
    'docs/partners/airgradient_one/logs/05-e2e/baseline_tests.txt',
    'docs/partners/airgradient_one/logs/05-e2e/combined_tests.txt',
    'docs/partners/airgradient_one/logs/05-e2e/run_all.txt',
    'docs/partners/airgradient_one/logs/06-bench/baseline_coverage_run.txt',
    'docs/partners/airgradient_one/logs/06-bench/baseline_pytest.txt',
    'docs/partners/airgradient_one/logs/06-bench/fault_tests.txt',
    'docs/partners/airgradient_one/logs/06-bench/fidelity_tests.txt',
    'docs/partners/airgradient_one/logs/06-bench/harness_tests.txt',
    'docs/partners/airgradient_one/logs/06-bench/new_tests_pytest.txt',
    'docs/partners/airgradient_one/logs/06-bench/poll_cost_tests.txt',
    'docs/partners/airgradient_one/logs/06-bench/soak_tests.txt',
    'docs/partners/airgradient_one/logs/07-frontend/10_baseline_airquality_pytest.txt',
    'docs/partners/airgradient_one/logs/08-improvements/coverage_baseline_run.txt',
    'docs/partners/airgradient_one/logs/08-improvements/coverage_withnew_run.txt',
    'docs/partners/airgradient_one/logs/08-improvements/new_tests_run.txt',
})


def violations(text):
    return {name for name, pattern in PATTERNS.items() if pattern.search(text)}


def tracked_violations():
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True)
    found = {}
    for rel in out.stdout.splitlines():
        if rel == SELF or Path(rel).suffix.lower() not in EXTENSIONS:
            continue
        path = ROOT / rel
        if path.stat().st_size > 2_000_000:
            continue
        hits = violations(path.read_text(encoding='utf-8', errors='replace'))
        if hits:
            found[rel] = hits
    return found


class NoLocalLeaksTest(unittest.TestCase):
    def test_detector_catches_synthetic_leaks(self):
        bs = chr(92)
        self.assertEqual(violations('C:' + bs + 'Users' + bs + 'TheBox' + bs + 'x.txt'), {'local-path'})
        self.assertEqual(violations('token ghp_' + 'A' * 36), {'secret'})
        self.assertEqual(violations('nothing to see here'), set())

    def test_no_new_local_paths_or_secrets(self):
        bad = []
        for rel, hits in sorted(tracked_violations().items()):
            if 'secret' in hits:
                bad.append(f'{rel}: secret pattern')
            elif hits - {'local-path'} or rel not in ALLOWLIST:
                bad.append(f'{rel}: {sorted(hits)}')
        self.assertEqual(bad, [], 'new leaks (clean the file or, only with a reason, allowlist it)')

    def test_allowlist_only_lists_still_violating_files(self):
        found = tracked_violations()
        stale = [rel for rel in sorted(ALLOWLIST) if 'local-path' not in found.get(rel, set())]
        self.assertEqual(stale, [], 'allowlist entries that no longer violate: remove them')
