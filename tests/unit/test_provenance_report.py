"""dev/provenance_report.py: git-metadata provenance figures for due diligence."""
import os
import subprocess
import tempfile
import unittest

from dev import provenance_report as P


class ProvenanceReportTests(unittest.TestCase):
    def test_counts_trailers_agents_and_mailmap(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')

            def git(*args, author='Dev <dev@example.org>'):
                name, email = author[:-1].split(' <')
                e = dict(env, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
                         GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email)
                subprocess.run(['git', *args], cwd=d, env=e, check=True, capture_output=True)

            git('init', '-q')
            git('commit', '-q', '--allow-empty', '-m', 'one')
            git('commit', '-q', '--allow-empty', '-m', 'two\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>')
            git('commit', '-q', '--allow-empty', '-m', 'three, drafted with Gemini', author='Old Name <dev@example.org>')
            git('commit', '-q', '--allow-empty', '-m', 'four', author='Muse Code <muse@example.com>')
            with open(os.path.join(d, '.mailmap'), 'w', encoding='utf-8') as f:
                f.write('Dev <dev@example.org> Old Name <dev@example.org>\n'
                        'Muse Code (AI agent) <muse@example.com> Muse Code <muse@example.com>\n')
            cwd = os.getcwd()
            os.chdir(d)
            try:
                r = P.collect()
            finally:
                os.chdir(cwd)
        self.assertEqual(r['commits'], 4)
        self.assertEqual(r['authors'], {'Dev': 3, 'Muse Code (AI agent)': 1})
        self.assertEqual(r['ai_authored_commits'], 1)
        self.assertEqual(r['commits_with_ai_coauthor_trailer'], 1)
        self.assertEqual(r['ai_coauthors'], {'Claude Opus': 1})
        self.assertEqual(r['commits_naming_another_ai_tool'], 1)
        self.assertIn('| Dev | 3 |', P.markdown(r))


if __name__ == '__main__':
    unittest.main()
