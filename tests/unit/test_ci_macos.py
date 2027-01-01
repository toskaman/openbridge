"""Each change is tested on an Intel Mac, and the same suite runs weekly on Apple silicon."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[2] / '.github' / 'workflows'


def _job(name, job):
    text = (WORKFLOWS / name).read_text(encoding='utf-8')
    return re.search(r'(?ms)^  %s:\n(.*?)(?=^  \S|\Z)' % job, text).group(1)


def _steps(job):
    return re.sub(r'(?m)^ *#.*\n', '', job[job.index('    steps:\n'):]).replace('${{ matrix.python-version }}', "'3.14.4'")


class MacosJobs(unittest.TestCase):
    def test_a_change_never_waits_for_an_apple_silicon_mac(self):
        verify = (WORKFLOWS / 'verify.yml').read_text(encoding='utf-8')
        code = re.sub(r'(?m)#.*$', '', verify)
        self.assertNotRegex(code, r'macos-(?!15-intel)')
        self.assertIn('macos-15-intel', _job('verify.yml', 'test'))

    def test_the_weekly_run_has_the_same_steps(self):
        weekly = _job('macos-weekly.yml', 'test')
        self.assertIn('runs-on: macos-26', weekly)
        self.assertEqual(_steps(weekly), _steps(_job('verify.yml', 'test')))

    def test_only_a_missing_machine_is_retried_and_not_forever(self):
        retry = _job('macos-weekly.yml', 'retry')
        self.assertIn("needs.test.result == 'cancelled'", retry)
        self.assertIn("< 4", retry)


if __name__ == '__main__':
    unittest.main()
