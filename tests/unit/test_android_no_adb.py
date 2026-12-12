"""A machine without adb: every ADB call raises the same clean error, and nothing is spawned."""
import unittest

from src.adapters.android import AndroidAdapter


class NoAdb(unittest.TestCase):
    def adapter(self):
        def forbidden(*args, **kwargs):
            raise AssertionError('Must not spawn ADB')

        a = AndroidAdapter(executable=None, runner=forbidden)
        a.executable = None                 # AndroidAdapter() would otherwise pick up a local adb
        a._handles = {'192.168.1.14:5555': 'android-abc'}
        return a

    def test_every_adb_call_raises_the_same_error(self):
        a = self.adapter()
        calls = {
            'screencap': lambda: a.screencap('192.168.1.14:5555'),
            'pull_file': lambda: a.pull_file('android-abc', '/sdcard/OpenBridge/a.bin'),
            'push_file': lambda: a.push_file('android-abc', b'data', 'a.bin'),
            'file_sha256': lambda: a.file_sha256('android-abc', '/sdcard/OpenBridge/a.bin'),
            'shell': lambda: a.shell('android-abc', ['getprop']),
            'install_companion': lambda: a.install_companion('android-abc', 'companion.apk'),
            'forward_companion': lambda: a.forward_companion('android-abc'),
        }
        for name, call in calls.items():
            with self.subTest(name), self.assertRaises(ValueError) as caught:
                call()
            self.assertEqual(str(caught.exception), 'ADB operation unavailable')

    def test_discover_reports_adb_missing(self):
        self.assertEqual(self.adapter().discover()['status'], 'ADB_MISSING')


if __name__ == '__main__':
    unittest.main()
