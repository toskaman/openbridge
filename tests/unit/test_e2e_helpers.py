"""Focused contracts for the shared E2E browser and server helpers."""
import threading
import unittest

from tests.e2e import _browser, _server


class FakeBrowser:
    def __init__(self):
        self.calls = []

    def new_page(self, **kwargs):
        self.calls.append(('page', kwargs))
        return kwargs

    def new_context(self, **kwargs):
        self.calls.append(('context', kwargs))
        return kwargs

    def close(self):
        self.calls.append(('close', {}))


class FakeEngine:
    def __init__(self, browser):
        self.browser = browser
        self.kwargs = None

    def launch(self, **kwargs):
        self.kwargs = kwargs
        return self.browser


class FakePlaywright:
    def __init__(self):
        self.browser = FakeBrowser()
        self.chromium = FakeEngine(self.browser)


class FakeServer:
    def __init__(self):
        self.stop = threading.Event()
        self.served = threading.Event()
        self.closed = False

    def serve_forever(self):
        self.served.set()
        self.stop.wait(2)

    def shutdown(self):
        self.stop.set()

    def server_close(self):
        self.closed = True


class E2EHelpers(unittest.TestCase):
    def test_browser_defaults_to_english_and_keeps_explicit_locale(self):
        pw = FakePlaywright()
        browser = _browser.launch(pw)

        self.assertTrue(pw.chromium.kwargs['headless'])
        self.assertEqual(browser.new_page()['locale'], 'en-US')
        self.assertEqual(browser.new_context()['locale'], 'en-US')
        self.assertEqual(browser.new_page(locale='fr-FR')['locale'], 'fr-FR')

    def test_running_closes_the_server_even_when_the_body_raises(self):
        server = FakeServer()

        with self.assertRaisesRegex(RuntimeError, 'body failure'):
            with _server.running(server):
                self.assertTrue(server.served.wait(1))
                raise RuntimeError('body failure')

        self.assertTrue(server.closed)


if __name__ == '__main__':
    unittest.main()
