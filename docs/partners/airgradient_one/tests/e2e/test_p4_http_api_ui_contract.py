"""P4 - OpenBridge HTTP API and UI contract (SIMULATED).

Starts the real server (`src.server.create_server`, the way tests/integration/test_http.py does), puts the
AirGradient loopback emulator behind its air-quality monitor, calls the air-quality endpoints and checks the
JSON against every field `src/ui/airquality.js` reads. Also asserts the CSRF and Origin rules documented in
docs/AIR_QUALITY.md ("Every POST needs the page's CSRF token and the exact origin").
Trace: logs/p4_http_ui_contract.jsonl.

Run from the repository root:
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python -m pytest <abs>/audit/e2e/tests/test_p4_http_api_ui_contract.py -q -p no:cacheprovider
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _trace import Trace  # noqa: E402

from src import airquality  # noqa: E402
from src.adapters.airgradient_one import AirgradientOne, AirgradientOneTransport  # noqa: E402
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator  # noqa: E402
from src.fabric.session import SessionJournal  # noqa: E402
from src.server import create_server  # noqa: E402
from src.voice import VoicePlayer  # noqa: E402

TRACE = Trace('p4_http_ui_contract', 'P4 HTTP API and UI contract')

# Exactly the snapshot fields src/ui/airquality.js reads, with the JS line that reads each one.
# Extracted mechanically: grep -o "snap\.[A-Za-z_]*" src/ui/airquality.js | sort -u
UI_SNAPSHOT_FIELDS = {
    'online': 'airquality.js:375, 415',
    'age_s': 'airquality.js:375, 385-388, 415',
    'error': 'airquality.js:381, 385, 415',
    'metrics': 'airquality.js:374, 392-394, 406',
    'alerts': 'airquality.js:372, 391',
    'thresholds': 'airquality.js:410',
    'examples': 'airquality.js:432',
    'config': 'airquality.js:373, 421-423 (poll_s, host, phone_alerts)',
    'tts': 'airquality.js:342',
}

# Fields the API also returns that the page does not read today (documented as extra API surface,
# not as a UI contract).
API_EXTRA_FIELDS = ('ok', 'host', 'device', 'model', 'firmware', 'read_at', 'state')


class ServerPipelines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['OPENBRIDGE_AIRQUALITY'] = '0'     # the test drives reads itself, never a background thread
        cls.emu = AirgradientOneEmulator(serialno='ecda3b1eaaaf', firmware='3.7.0')
        cls.emu_http = cls.emu.serve_http()
        cls.emu_port = cls.emu_http.server_port

        cls.root = Path(tempfile.mkdtemp())
        cls.server = create_server(0, fabric_salt=b'audit-salt',
                                   session_journal=SessionJournal(cls.root / 'session.json'))
        # Replace the AirGradient monitor with one whose reader is the loopback emulator (SIMULATED),
        # and the voice player with one that has its own config file, so no user setting is touched.
        config_path = cls.root / 'airquality.json'
        airquality.save_config({'host': '127.0.0.1', 'poll_s': 15, 'repeat_s': 300}, path=config_path)
        port = cls.emu_port
        cls.server.airquality = airquality.AirQualityMonitor(
            config_path=config_path,
            reader=lambda host: {f['name']: f['value']
                                 for f in AirgradientOne(AirgradientOneTransport(host, port=port)).facts()},
            discover=lambda: '127.0.0.1',
            clock=lambda: 1000.0,
        )
        class SilentPlayer:
            name = 'audit'

            @staticmethod
            def play(_wav):
                return None

            @staticmethod
            def stop():
                return None

            @staticmethod
            def available():
                return False

        cls.server.voice = VoicePlayer(
            config_path=cls.root / 'voice.json',
            synth=lambda text, lang: {'wav': b'RIFF', 'engine': 'audit', 'cached': False},
            player=SilentPlayer())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_port
        cls.origin = 'http://127.0.0.1:%d' % cls.port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        try:
            cls.server.voice.close()
        except Exception:
            pass
        cls.emu_http.shutdown()
        cls.emu_http.server_close()

    def setUp(self):
        self.emu.measures['pm02'] = 11
        self.emu.measures['rco2'] = 612

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        raw = response.read()
        result = response.status, raw, dict(response.getheaders())
        conn.close()
        return result

    def csrf(self):
        return json.loads(self.request('GET', '/api/session')[1])['csrf_token']

    def post(self, path, payload, token=None, origin=None, content_type='application/json'):
        headers = {'Content-Type': content_type}
        if token is not None:
            headers['X-CSRF-Token'] = token
        if origin is not None:
            headers['Origin'] = origin
        return self.request('POST', path, json.dumps(payload), headers)

    def test_get_airquality_snapshot_carries_every_field_the_ui_reads(self):
        code, raw, headers = self.request('GET', '/api/airquality')
        snapshot = json.loads(raw)
        missing = [field for field in UI_SNAPSHOT_FIELDS if field not in snapshot]
        missing_extra = [field for field in API_EXTRA_FIELDS if field not in snapshot]
        TRACE.hop('http.get_airquality', status=code, keys=sorted(snapshot), missing=missing,
                  missing_api_extra=missing_extra, content_type=headers.get('Content-Type'))
        self.assertEqual(code, 200)
        self.assertEqual(missing, [], 'the UI reads these fields; the server must send all of them')
        self.assertEqual(missing_extra, [], 'extra API surface the page does not read yet')
        self.assertEqual(headers['Content-Type'], 'application/json')

        # Types the JS relies on.
        self.assertIsInstance(snapshot['ok'], bool)
        self.assertIsInstance(snapshot['online'], bool)
        self.assertIsInstance(snapshot['metrics'], dict)
        self.assertIsInstance(snapshot['alerts'], list)
        self.assertIsInstance(snapshot['examples'], list)
        self.assertIsInstance(snapshot['config'], dict)
        self.assertEqual(set(snapshot['thresholds']), {'pm25', 'co2', 'co2_danger'})
        self.assertEqual(snapshot['thresholds'], {'pm25': 500.0, 'co2': 1500.0, 'co2_danger': 1800.0})
        self.assertIn(snapshot['state'], ('ok', 'warning', 'danger'))
        self.assertIn('poll_s', snapshot['config'])
        self.assertIn('host', snapshot['config'])
        self.assertIn('phone_alerts', snapshot['config'])
        self.assertIn('languages', snapshot['tts'])
        self.assertIn('en', snapshot['tts']['languages'])

        # Example sentences are built by the same code as a live alert and labelled as examples.
        self.assertEqual(len(snapshot['examples']), 3)
        for example in snapshot['examples']:
            self.assertTrue(example['example'])
            self.assertEqual(set(example['label']), {'fr', 'en'})
            self.assertEqual(set(example['say']), {'fr', 'en'})
            self.assertEqual(set(example['text']), {'fr', 'en'})

    def test_post_read_returns_a_snapshot_the_ui_renders(self):
        token = self.csrf()
        code, raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=token, origin=self.origin)
        snapshot = json.loads(raw)
        TRACE.hop('http.post_read', status=code, online=snapshot.get('online'),
                  age_s=snapshot.get('age_s'), metrics=snapshot.get('metrics'),
                  alerts=[a['key'] for a in snapshot.get('alerts', [])])
        self.assertEqual(code, 200)
        self.assertTrue(snapshot['online'])
        self.assertEqual(snapshot['device'], 'AirGradient ONE')
        self.assertEqual(snapshot['model'], 'I-9PSL-DE')
        self.assertEqual(snapshot['firmware'], '3.7.0')
        self.assertEqual(snapshot['metrics']['pm02'], 11)
        self.assertEqual(snapshot['metrics']['rco2'], 612)
        self.assertIsNotNone(snapshot['age_s'])
        self.assertIsNone(snapshot['error'])
        self.assertEqual(snapshot['state'], 'ok')

    def test_post_read_reaches_the_thresholds_through_the_real_device_path(self):
        token = self.csrf()
        self.emu.measures['pm02'] = 501
        self.emu.measures['rco2'] = 1650
        code, raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=token, origin=self.origin)
        snapshot = json.loads(raw)
        TRACE.hop('http.post_read_alert', status=code, state=snapshot.get('state'),
                  alerts=[{'key': a['key'], 'level': a['level'], 'say_fr': a['say']['fr']}
                          for a in snapshot.get('alerts', [])])
        self.assertEqual(code, 200)
        self.assertEqual(snapshot['state'], 'warning')
        # Both are warnings, so the list keeps insertion order: pm25 is appended before co2
        # (src/airquality.py:236-252); danger sorts first only when levels differ.
        keys = [a['key'] for a in snapshot['alerts']]
        self.assertEqual(keys, ['pm25', 'co2'])
        for alert in snapshot['alerts']:
            self.assertEqual(set(alert['title']), {'fr', 'en'})
            self.assertEqual(set(alert['text']), {'fr', 'en'})
            self.assertEqual(set(alert['say']), {'fr', 'en'})

    def test_post_test_returns_a_labelled_simulated_sentence(self):
        token = self.csrf()
        for scenario in ('pm25', 'co2', 'co2_danger'):
            with self.subTest(scenario=scenario):
                code, raw, _ = self.post('/api/airquality/test', {'device_id': 'air', 'scenario': scenario},
                                         token=token, origin=self.origin)
                doc = json.loads(raw)
                TRACE.hop('http.post_test', status=code, scenario=scenario, simulated=doc.get('simulated'),
                          say_fr=doc.get('alert', {}).get('say', {}).get('fr'))
                self.assertEqual(code, 200)
                self.assertTrue(doc['simulated'])
                self.assertEqual(doc['test'], scenario)
                self.assertEqual(set(doc['alert']['say']), {'fr', 'en'})
        code, _raw, _ = self.post('/api/airquality/test', {'device_id': 'air', 'scenario': 'nope'},
                                  token=token, origin=self.origin)
        self.assertEqual(code, 400)

    def test_post_settings_returns_updated_snapshot_and_clamps_repeat_delay(self):
        token = self.csrf()
        code, raw, _ = self.post('/api/airquality/settings', {'device_id': 'air', 'repeat_s': 10, 'poll_s': 30},
                                 token=token, origin=self.origin)
        snapshot = json.loads(raw)
        TRACE.hop('http.post_settings', status=code, config=snapshot.get('config'))
        self.assertEqual(code, 200)
        self.assertEqual(snapshot['config']['poll_s'], 30)
        self.assertEqual(snapshot['config']['repeat_s'], 300, 'the five-minute anti-spam floor holds')
        code, _raw, _ = self.post('/api/airquality/settings', {'device_id': 'air', 'host': 'bad host!'},
                                  token=token, origin=self.origin)
        self.assertEqual(code, 400)

    def test_post_ask_answers_without_numbers(self):
        token = self.csrf()
        code, raw, _ = self.post('/api/airquality/ask', {'device_id': 'air', 'text': 'Is the air good?',
                                                         'lang': 'en'},
                                 token=token, origin=self.origin)
        doc = json.loads(raw)
        TRACE.hop('http.post_ask', status=code, intent=doc.get('intent'), lang=doc.get('lang'),
                  text=doc.get('text'))
        self.assertEqual(code, 200)
        self.assertEqual(doc['lang'], 'en')
        self.assertTrue(doc['text'])
        self.assertNotRegex(doc['text'], r'\d')

    def test_post_without_csrf_token_is_refused(self):
        code, raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=None, origin=self.origin)
        TRACE.hop('http.csrf_missing', status=code, body=json.loads(raw))
        self.assertEqual(code, 403)
        self.assertEqual(json.loads(raw)['error'], 'Origin or CSRF check failed')

    def test_post_with_wrong_origin_is_refused(self):
        token = self.csrf()
        code, raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=token,
                                 origin='http://127.0.0.1:1')
        TRACE.hop('http.origin_wrong', status=code, body=json.loads(raw))
        self.assertEqual(code, 403)

    def test_post_without_origin_header_is_refused(self):
        token = self.csrf()
        code, _raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=token, origin=None)
        TRACE.hop('http.origin_absent', status=code)
        self.assertEqual(code, 403)

    def test_post_wrong_origin_with_right_token_never_reaches_the_device(self):
        token = self.csrf()
        before = len(self.emu.history)
        self.post('/api/airquality/settings', {'device_id': 'air', 'host': '192.168.1.50'},
                  token=token, origin='http://evil.example')
        TRACE.hop('http.origin_refusal_no_device_write', emulator_history_before=before,
                  emulator_history_after=len(self.emu.history))
        self.assertEqual(len(self.emu.history), before)

    def test_get_with_foreign_host_header_is_refused(self):
        code, raw, _ = self.request('GET', '/api/airquality', headers={'Host': 'evil.example'})
        TRACE.hop('http.host_header', status=code, body=json.loads(raw))
        self.assertEqual(code, 403)

    def test_post_requires_json_content_type(self):
        token = self.csrf()
        code, raw, _ = self.post('/api/airquality/read', {'device_id': 'air'}, token=token,
                                 origin=self.origin, content_type='text/plain')
        TRACE.hop('http.content_type', status=code, body=json.loads(raw))
        self.assertEqual(code, 415)

    def test_post_body_must_carry_a_device_id(self):
        token = self.csrf()
        code, _raw, _ = self.post('/api/airquality/read', {}, token=token, origin=self.origin)
        TRACE.hop('http.device_id_required', status=code)
        self.assertEqual(code, 400)


if __name__ == '__main__':
    unittest.main()
