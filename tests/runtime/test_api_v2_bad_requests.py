"""A request with the wrong JSON types is answered (400), and no handler failure cuts the connection."""
import http.client
import json
import threading
import unittest
from unittest import mock

from src.runtime import api_v2, script_editor
from src.server import create_server


class BadRequests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(0)
        threading.Thread(target=cls.server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path, body):
        port = self.server.server_port
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
        try:
            conn.request('POST', path, json.dumps(body), {
                'Origin': 'http://127.0.0.1:%d' % port, 'X-CSRF-Token': self.server.csrf_token,
                'Content-Type': 'application/json'})
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            conn.close()

    def test_a_body_that_is_not_an_object_is_a_400_everywhere(self):
        for path in api_v2.POST_ROUTES:
            if path.startswith('/api/v2/ai/providers'):
                continue                    # its own dispatcher, same answer
            for body in ([], 'text', 5):
                with self.subTest(path=path, body=body):
                    self.assertEqual(api_v2.post(self.server, path, body)[0], 400)

    def test_wrong_field_types_are_400(self):
        for path, body in (
                ('/api/v2/companion_modules', []),
                ('/api/v2/migrate/propose', {'text': 5}),
                ('/api/v2/migrate/propose', {'source': [1]}),
                ('/api/v2/execute', {'primitive_id': ['read_facts']}),
                ('/api/v2/skill_policy', {'skill_id': {'a': 1}}),
                ('/api/v2/library/run', {'id': [1], 'consent': True}),
                ('/api/v2/transplant/get', {'transplant_id': [1]}),
                ('/api/v2/remote_controls', {'relay_id': {'a': 1}, 'consent': True}),
                ('/api/v2/capabilities/layouts', {'name': 5}),
                ('/api/v2/dashboards/patch', {'add': 5, 'consent': True}),
                ('/api/v2/dashboards/patch', {'remove': [[1]], 'consent': True}),
                ('/api/v2/hardware/rank', {'task': [1]}),
                ('/api/v2/automations/script/export', {'triggers': 5}),
                ('/api/v2/command/execute', {'intent': 'x', 'consent': True, 'preview': {'fingerprint': 'x'}})):
            with self.subTest(path=path, body=body):
                status, reply = self.post(path, body)
                self.assertEqual(status, 400, reply)
                self.assertTrue(reply['error'])

    def test_an_unexpected_failure_is_a_logged_500(self):
        with mock.patch.object(api_v2, 'post', side_effect=RuntimeError('secret detail')), \
                self.assertLogs('src.server', 'ERROR'):
            status, reply = self.post('/api/v2/execute', {})
        self.assertEqual((status, reply['code']), (500, 'INTERNAL'))
        self.assertNotIn('secret detail', json.dumps(reply))

    def test_scripts_without_pyyaml(self):
        script = json.dumps({'metadata': {'name': 'Evening'}, 'starters': [], 'actions': []})
        with mock.patch.object(script_editor, 'yaml', None):
            self.assertEqual(self.post('/api/v2/automations/script/parse', {'script': script})[0], 200)
            for path in ('/api/v2/automations/script/parse', '/api/v2/automations/script/validate'):
                status, reply = self.post(path, {'script': 'metadata:\n  name: Evening\n'})
                self.assertEqual((status, reply.get('code')), (409, 'MISSING_DEPENDENCY'), reply)
                self.assertIn('PyYAML', reply['error'])
            status, reply = self.post('/api/v2/automations/script/export', {'name': 'Evening', 'triggers': [], 'actions': []})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(reply['script'])['metadata']['name'], 'Evening')   # JSON is valid YAML
            status, reply = self.post('/api/v2/automations/script/parse', {'script': '{"metadata": '})
            self.assertEqual(status, 400, reply)


if __name__ == '__main__':
    unittest.main()
