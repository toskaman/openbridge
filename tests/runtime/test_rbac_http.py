"""RBAC over the real local HTTP server: the token sent by the client must reach the check."""
import http.client
import json
import os
import tempfile
import threading
import unittest
from unittest import mock

from src.fabric.session import SessionJournal
from src.runtime import api_v2
from src.runtime.rbac import RbacPolicy
from src.server import create_server


class RbacOverHttp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {k: v for k, v in os.environ.items() if k != 'OB_RBAC_ENABLED'}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = create_server(0, fabric_salt=b'rbac-http', session_journal=SessionJournal(tmp.name + '/s.json'))
        self.server.state_dir = tmp.name
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.csrf = json.loads(self.request('GET', '/api/session')[1])['csrf_token']

    def request(self, method, path, body=None, token=None):
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        if method == 'POST':
            headers.update({'Origin': 'http://127.0.0.1:%d' % self.server.server_port,
                            'X-CSRF-Token': self.csrf, 'Content-Type': 'application/json'})
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def calls(self, token=None):
        return (self.request('GET', '/api/v2/fleet', token=token)[0],
                self.request('POST', '/api/v2/fleet/enroll', {'site_id': 's1'}, token=token)[0])

    def test_rbac_off_needs_no_token_and_ignores_one(self):
        self.assertEqual(self.calls(), (200, 200))
        self.assertEqual(self.calls(token='whatever'), (200, 200))

    def test_rbac_on_checks_the_token_the_client_sent(self):
        store = api_v2.api_token_store(self.server)
        admin, _ = store.issue_token(subject='admin-1', roles=['admin'])
        viewer, _ = store.issue_token(subject='viewer-1', roles=['viewer'])
        self.server.rbac_policy = RbacPolicy(enabled=True)
        self.assertEqual(self.calls(), (401, 401))
        self.assertEqual(self.calls(token='ob_tok_invalid'), (401, 401))
        self.assertEqual(self.calls(token=admin[:-1] + ('a' if admin[-1] != 'a' else 'b')), (401, 401))
        self.assertEqual(self.calls(token=viewer), (200, 403))
        self.assertEqual(self.calls(token=admin), (200, 200))


if __name__ == '__main__':
    unittest.main()
