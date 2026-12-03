"""Industrial HUD webhook: operator answers may only be called back on the local network, with no proxy or redirect."""
import unittest

from src.glasses import industrial_feed as F


class Callback(unittest.TestCase):
    def test_local_callbacks_are_accepted(self):
        for url in ('http://127.0.0.1:8080/answers', 'http://192.168.1.50/hook', 'https://scada.local/ack', None, ''):
            with self.subTest(url=url):
                self.assertEqual(F._check_callback(url), url or None)

    def test_internet_and_odd_callbacks_are_refused(self):
        for url in ('https://hooks.example.com/x', 'http://8.8.8.8/x', 'ftp://192.168.1.2/x', 'file:///etc/passwd',
                    'http:///nohost', 'http://user@evil.example/x'):
            with self.subTest(url=url):
                with self.assertRaises(PermissionError):
                    F._check_callback(url)

    def test_callback_opener_ignores_proxies_and_redirects(self):
        handlers = F._CALLBACK_OPENER.handlers
        proxies = [h for h in handlers if h.__class__.__name__ == 'ProxyHandler']
        self.assertTrue(all(not getattr(h, 'proxies', {}) for h in proxies))
        self.assertTrue(any(isinstance(h, F._NoRedirect) for h in handlers))


if __name__ == '__main__':
    unittest.main()
