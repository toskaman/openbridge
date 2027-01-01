"""Oracle HTTP redirect refusal on loopback: the glasses oracle's JSON POST helper, its
Ollama /api/tags vision probe, and the mic oracle's server dispatch must never follow a
redirection to an unchecked target (cloud backends carry API keys; the siblings in local_meta
and custom_provider already refuse). Pins all three sites, on both the httpx and the urllib
fallback path of the shared POST helper, and proves the redirect target is never contacted."""

import importlib.util
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from src.ai import mic_oracle, oracle

HAS_HTTPX = importlib.util.find_spec('httpx') is not None


class RedirectFake:
    def __init__(self):
        self.hits = []
        self.lock = threading.Lock()


def _serve(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, raw=b'{"result": "ok", "models": [], "response": "ok"}', extra=None):
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _handle(self):
            # Unread request bytes make Windows reset the connection before the client sees the reply.
            self.rfile.read(int(self.headers.get('Content-Length') or 0))
            with fake.lock:
                fake.hits.append(self.path)
            if self.path == '/redirected':
                self._reply(200)
            else:
                self._reply(302, b'', {'Location': 'http://127.0.0.1:%d/redirected' % self.server.server_port})

        do_GET = _handle
        do_POST = _handle

    return Handler


class OracleRedirectTests(unittest.TestCase):
    def setUp(self):
        self.fake = RedirectFake()
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), _serve(self.fake))
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.srv.server_port

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_post_json_urllib_fallback_refuses_redirect(self):
        with mock.patch.object(oracle, '_httpx', None):
            with self.assertRaises(urllib.error.HTTPError):
                oracle._http_post_json(self.base + '/api/generate', {'model': 'm'})
        self.assertNotIn('/redirected', self.fake.hits)

    @unittest.skipUnless(HAS_HTTPX, 'httpx is not installed')
    def test_post_json_httpx_does_not_follow_redirect(self):
        with mock.patch.object(oracle, '_HTTP_CLIENT', None):
            with self.assertRaises(Exception):
                oracle._http_post_json(self.base + '/api/generate', {'model': 'm'})
        self.assertNotIn('/redirected', self.fake.hits)

    def test_vision_tags_probe_refuses_redirect(self):
        with mock.patch.object(oracle, '_OLLAMA_URL', self.base + '/api/generate'), \
                mock.patch.object(oracle, '_VISION_MODEL', ''), \
                mock.patch.object(oracle, '_VISION_PICK', {}):
            self.assertIsNone(oracle.vision_model(timeout=5))
        self.assertNotIn('/redirected', self.fake.hits)

    def test_send_to_oracle_refuses_redirect(self):
        with self.assertRaises(urllib.error.HTTPError):
            mic_oracle.send_to_oracle(transcript='bonjour', server_url=self.base)
        self.assertNotIn('/redirected', self.fake.hits)


if __name__ == '__main__':
    unittest.main()
