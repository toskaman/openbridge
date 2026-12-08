"""Execute the read-only CLI handlers, not only their argparse surface.

Every case runs ``cli.main`` with JSON output inside a temporary
``LOCALAPPDATA`` and evidence directory. The commands read local catalogs or
state; none may contact a network, subprocess, model, service or physical
device. Commands that initialize an internal journal/lock are tested
separately and their storage is seeded before the run.
"""
import contextlib
import io
import json
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import cli


class CliReadOnlyExecution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = mock.patch.dict(os.environ, {
            'LOCALAPPDATA': str(self.root / 'local'),
            'OPENBRIDGE_EVIDENCE_DIR': str(self.root / 'evidence'),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        for target in ('socket.create_connection', 'socket.socket.connect'):
            guard = mock.patch(target, side_effect=AssertionError(
                'read-only command attempted network'))
            guard.start()
            self.addCleanup(guard.stop)
        for name in ('Popen', 'run', 'call', 'check_output'):
            guard = mock.patch('subprocess.' + name,
                               side_effect=AssertionError('read-only command attempted subprocess'))
            guard.start()
            self.addCleanup(guard.stop)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(['--json', *argv])
        return code, out.getvalue(), err.getvalue()

    def document(self, argv):
        code, out, err = self.run_cli(argv)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(err, '')
        self.assertNotIn('Traceback', out + err)
        doc = json.loads(out)
        self.assertEqual(doc['cli_version'], 1)
        self.assertEqual(doc['command'], ' '.join(argv))
        self.assertTrue(doc['ok'], doc)
        self.assertIsNone(doc['error'])
        return doc

    def snapshot_local(self):
        """Every file the CLI can reasonably write: private root and evidence."""
        out = {}
        for base in (self.root / 'local' / 'OpenBridge', self.root / 'evidence'):
            if base.exists():
                out.update({str(p.relative_to(self.root)): p.read_bytes()
                            for p in base.rglob('*') if p.is_file()})
        return out

    def test_pure_read_only_handlers_do_not_touch_private_state(self):
        before = self.snapshot_local()
        cases = (
            (('quality', 'status'), 'enabled', False),
            (('links', 'list'), 'links', []),
            (('skills', 'list'), 'skills', []),
            (('approvals', 'list'), 'approvals', []),
            (('evidence', 'list'), 'artifacts', []),
        )
        for argv, key, expected in cases:
            with self.subTest(command=' '.join(argv)):
                data = self.document(argv)['data']
                self.assertIn(key, data)
                self.assertEqual(data[key], expected)
        self.assertEqual(self.snapshot_local(), before)

    def test_skills_packs_reads_only_the_pinned_builtin_catalog(self):
        data = self.document(('skills', 'packs'))['data']
        self.assertTrue(data['packs'])
        self.assertIn('cinema', [p['id'] for p in data['packs']])
        for pack in data['packs']:
            self.assertTrue(pack['id'])
            self.assertTrue(pack['version'])
            self.assertTrue(pack['roles'])

    def test_skills_list_reads_a_seeded_recipe_without_rewriting_it(self):
        from src.runtime.skill_library import Library
        library = Library(None)
        recipe = library.add({'name': 'Read the desk facts', 'description': '',
                              'trigger': {'kind': 'manual'},
                              'steps': [{'device': 'desk', 'primitive': 'read_facts', 'params': {}}]})
        before = library.path.read_bytes()

        rows = self.document(('skills', 'list'))['data']['skills']

        self.assertEqual([row['id'] for row in rows], [recipe['id']])
        self.assertEqual(rows[0]['name'], 'Read the desk facts')
        self.assertEqual(rows[0]['steps'], 1)
        self.assertEqual(library.path.read_bytes(), before)

    def test_links_list_reads_a_seeded_link_without_rewriting_it(self):
        from src.runtime.device_links import Links
        links = Links(None)
        link = links.add('media_player.tv', 'playing', 'light.desk', 'ha_command',
                         {'action': 'turn_on'}, title='Desk follows the TV')
        before = links.path.read_bytes()

        rows = self.document(('links', 'list'))['data']['links']

        self.assertEqual([row['id'] for row in rows], [link['id']])
        self.assertEqual(rows[0]['when']['state'], 'playing')
        self.assertEqual(links.path.read_bytes(), before)

    def test_approvals_list_does_not_claim_a_pending_request(self):
        cli.pending_save({'req-read-only': {
            'text': 'dim the desk light', 'hash': 'preview-hash', 'created': 1,
        }})
        before = cli.pending_path().read_bytes()

        rows = self.document(('approvals', 'list'))['data']['approvals']

        self.assertEqual(rows, [{'request_id': 'req-read-only', 'text': 'dim the desk light',
                                 'hash': 'preview-hash', 'created': 1}])
        self.assertEqual(cli.pending_path().read_bytes(), before)

    def test_sessions_list_reads_a_seeded_session_without_rewriting_it(self):
        private = self.root / 'local' / 'OpenBridge'
        private.mkdir(parents=True)
        session_path = private / 'cli_sessions.json'
        session_lock = private / 'cli_sessions.lock'
        session_path.write_text(json.dumps([{'id': 'chg-demo', 'kind': 'companion_installed',
                                             'state': 'OPEN'}]), encoding='utf-8')
        session_lock.write_bytes(b'0')
        before = self.snapshot_local()

        sessions = self.document(('sessions', 'list'))['data']['sessions']

        self.assertEqual([row['id'] for row in sessions], ['chg-demo'])
        self.assertEqual(self.snapshot_local(), before)

    def test_workflows_list_reads_a_seeded_workflow_without_rewriting_it(self):
        private = self.root / 'local' / 'OpenBridge'
        private.mkdir(parents=True)
        workflow_path = private / 'cli_workflows.json'
        workflow_lock = private / 'cli_workflows.lock'
        workflow_path.write_text(json.dumps({
            'version': 1,
            'workflows': {'wf-demo': {'workflow_id': 'wf-demo', 'status': 'waiting_approval'}},
        }), encoding='utf-8')
        workflow_lock.write_bytes(b'0')
        before = self.snapshot_local()

        workflows = self.document(('workflows', 'list'))['data']['workflows']

        self.assertEqual(workflows, [{'workflow_id': 'wf-demo', 'status': 'waiting_approval'}])
        self.assertEqual(self.snapshot_local(), before)

    def test_sessions_list_reports_a_corrupt_journal_without_rewriting_it(self):
        private = self.root / 'local' / 'OpenBridge'
        private.mkdir(parents=True)
        session_path = private / 'cli_sessions.json'
        session_lock = private / 'cli_sessions.lock'
        session_path.write_text('{broken', encoding='utf-8')
        session_lock.write_bytes(b'0')
        before = self.snapshot_local()

        code, out, err = self.run_cli(('sessions', 'list'))

        self.assertEqual(code, 1, out + err)
        self.assertEqual(json.loads(out)['error']['code'], 'SESSION_CORRUPT')
        self.assertEqual(self.snapshot_local(), before)

    def test_workflows_list_treats_corrupt_state_as_empty_without_rewriting_it(self):
        private = self.root / 'local' / 'OpenBridge'
        private.mkdir(parents=True)
        workflow_path = private / 'cli_workflows.json'
        workflow_lock = private / 'cli_workflows.lock'
        workflow_path.write_text('{broken', encoding='utf-8')
        workflow_lock.write_bytes(b'0')
        before = self.snapshot_local()

        data = self.document(('workflows', 'list'))['data']

        self.assertEqual(data['workflows'], [])
        self.assertEqual(self.snapshot_local(), before)

    def test_quality_status_does_not_rewrite_its_consent_file(self):
        from src.runtime.quality_reports import Quality
        quality = Quality()
        quality.enable()
        before = quality.path.read_bytes()

        status = self.document(('quality', 'status'))['data']

        self.assertTrue(status['enabled'])
        self.assertEqual(quality.path.read_bytes(), before)

    def test_evidence_list_does_not_rewrite_its_artifacts(self):
        evidence = Path(os.environ['OPENBRIDGE_EVIDENCE_DIR'])
        evidence.mkdir()
        artifact = evidence / 'receipt.json'
        artifact.write_bytes(b'read-only')
        before = self.snapshot_local()

        artifacts = self.document(('evidence', 'list'))['data']['artifacts']

        self.assertEqual(artifacts, [{'name': 'receipt.json', 'bytes': 9}])
        self.assertEqual(self.snapshot_local(), before)


if __name__ == '__main__':
    unittest.main()
