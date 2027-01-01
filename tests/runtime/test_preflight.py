import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from src.runtime import preflight as p


class Preflight(unittest.TestCase):
    def test_model_digest_pinning(self):
        def fetch(url):
            if ':11437' in url:
                return {'models': [{'name': 'llama3.2:3b-instruct-q4_K_M', 'digest': p.MODELS[11437][1]}]}
            return {'models': [{'name': 'muse-glimmer:30b-q4_K_M', 'digest': '00000000'}]}
        r = {x['check']: x['status'] for x in p.models(fetch)}
        self.assertEqual(r['model:llama3.2:3b-instruct-q4_K_M'], 'OK')
        self.assertEqual(r['model:muse-glimmer:30b-q4_K_M'], 'MISMATCH')

    def test_absent_services_are_optional(self):
        def down(url):
            raise OSError()
        self.assertTrue(all(x['status'] == 'OPTIONAL_ABSENT' and not x['required'] for x in p.models(down)))

    def test_models_default_fetch_refuses_redirect(self):
        hits = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                hits.append(self.path)
                if self.path == '/redirected':
                    raw = b'{"models": []}'
                    self.send_response(200)
                else:
                    raw = b''
                    self.send_response(302)
                    self.send_header('Location', 'http://127.0.0.1:%d/redirected' % self.server.server_port)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            models = {srv.server_port: ('fake-model', '0' * 64, 'test')}
            with mock.patch.object(p, 'MODELS', models):
                out = p.models()
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertTrue(all(x['status'] == 'OPTIONAL_ABSENT' for x in out))
        self.assertNotIn('/redirected', hits)

    def test_only_built_in_models_pinned(self):
        from src.ai.registry import BUILT_IN_MODELS
        self.assertTrue({m for m, _, _ in p.MODELS.values()} <= BUILT_IN_MODELS)

    def test_ready_depends_on_required_only(self):
        res = p.run_all(lambda url: (_ for _ in ()).throw(OSError()))
        self.assertIsInstance(p.ready(res), bool)
        self.assertTrue(any(r['check'] == 'python' for r in res))


if __name__ == '__main__':
    unittest.main()
