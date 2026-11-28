"""The PC says which Companions are behind and updates them over adb with consent (SIMULATED: fake install path)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.runtime import companion_update as CU


def server(tmp, version_code=16, relays=None, attached=('android-h1',)):
    apk = Path(tmp) / 'openbridge-companion.apk'
    apk.write_bytes(b'apk')
    if version_code is not None:
        apk.with_suffix('.json').write_text(json.dumps({'version_name': '0.16.0', 'version_code': version_code, 'bytes': 3, 'sha256': 'ab'}),
                                            encoding='utf-8')
    calls = []

    def install(handle):
        calls.append(handle)
        return 202, {'state': 'RETRYING', 'attempts': 0}
    srv = SimpleNamespace(companion_apk=apk, relays=SimpleNamespace(relays=relays or {}),
                          android=SimpleNamespace(_handles={'SER1': h for h in attached}), start_companion_install=install,
                          companion_install={'state': 'IDLE'})
    return srv, calls


class Updates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def relays(self):
        return {'r-old': {'device_key': 'android-h1', 'version_code': 15, 'app_version': '0.15.0', 'online': True},
                'r-new': {'device_key': 'android-h2', 'version_code': 16, 'app_version': '0.16.0', 'online': True},
                'r-quiet': {'device_key': 'android-h3', 'online': False}}

    def test_each_screen_gets_a_clear_state(self):
        srv, _ = server(self.tmp, relays=self.relays())
        st = {s['relay_id']: s for s in CU.api_state(srv)['screens']}
        self.assertEqual((st['r-old']['state'], st['r-old']['can_install']), ('update_available', True))
        self.assertEqual((st['r-new']['state'], st['r-new']['can_install']), ('current', False))   # not attached over adb
        self.assertEqual(st['r-quiet']['state'], 'unknown')                                          # Companion too old to say
        self.assertEqual(CU.api_state(srv)['available']['version_name'], '0.16.0')

    def test_update_needs_consent_an_apk_and_an_adb_link(self):
        srv, calls = server(self.tmp, relays=self.relays())
        for body, status in (({'relay_id': 'r-old'}, 403), ({'relay_id': 'r-old', 'consent': True, 'x': 1}, 400),
                             ({'relay_id': 'nope', 'consent': True}, 404), ({'relay_id': 'r-new', 'consent': True}, 409)):
            with self.assertRaises(CU.UpdateError) as e:
                CU.api_update(srv, body)
            self.assertEqual(e.exception.status, status, body)
        self.assertEqual(calls, [])
        out = CU.api_update(srv, {'relay_id': 'r-old', 'consent': True})
        self.assertEqual((calls, out['relay_id']), (['android-h1'], 'r-old'))       # adb install -r on that device only

    def test_no_build_info_means_no_offer(self):
        srv, _ = server(self.tmp, version_code=None, relays=self.relays())
        self.assertIsNone(CU.available(srv))
        self.assertEqual({s['state'] for s in CU.screens(srv)} - {'unknown'}, {'no_apk'})
        with self.assertRaises(CU.UpdateError):
            CU.api_update(srv, {'relay_id': 'r-old', 'consent': True})

    def test_build_writes_the_version_the_pc_offers(self):
        from dev import build_companion as B
        manifest = (B.SRC / 'AndroidManifest.xml').read_text(encoding='utf-8')
        name, code = B.manifest_version(manifest)
        self.assertRegex(name, r'^\d+\.\d+\.\d+$')
        self.assertGreaterEqual(code, 16)
        self.assertEqual(int(name.split('.')[1]), code)                            # 0.16.0 <-> 16: one number to bump


if __name__ == '__main__':
    unittest.main()
