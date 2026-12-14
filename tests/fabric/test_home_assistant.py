"""Home Assistant bridge against a simulated Home Assistant REST API (SIMULATED_VERIFIED; no real instance in CI)."""
import json
import os
import queue
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from src.adapters import home_assistant as HA
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry
from src.runtime.primitives import Executor

TOKEN = 'good-token'


def initial_states():
    def e(eid, state, **attrs):
        return {'entity_id': eid, 'state': state, 'attributes': attrs}
    return {s['entity_id']: s for s in (
        e('light.living_room', 'on', brightness=128, supported_color_modes=['brightness'], friendly_name='Living room'),
        e('light.desk', 'on', brightness=102, color_mode='color_temp', color_temp_kelvin=2700,
          supported_color_modes=['color_temp', 'hs'], min_color_temp_kelvin=2200, max_color_temp_kelvin=6500,
          friendly_name='Desk'),
        e('light.strip', 'on', brightness=255, color_mode='hs', hs_color=[240.0, 80.0],
          supported_color_modes=['hs'], friendly_name='Strip'),
        e('switch.coffee', 'off', friendly_name='Coffee machine'),
        e('fan.living_room', 'on', percentage=50, supported_features=1, friendly_name='Living room fan'),
        e('climate.hall', 'heat', temperature=19.0, min_temp=7, max_temp=30,
          hvac_modes=['off', 'heat', 'cool', 'auto'], friendly_name='Hall'),
        e('media_player.tv', 'playing', volume_level=0.2, is_volume_muted=False, supported_features=16829,
          friendly_name='TV'),
        e('cover.garage', 'closed', device_class='garage', friendly_name='Garage'),
        e('cover.blinds', 'closed', device_class='blind', friendly_name='Blinds'),
        e('lock.front_door', 'unlocked', friendly_name='Front door'),
        e('vacuum.robot', 'docked', friendly_name='Robot'),
        e('alarm_control_panel.home', 'armed_away', friendly_name='Alarm'),
        e('camera.door', 'idle', friendly_name='Door camera'),
        e('person.owner', 'home', friendly_name='Owner'),
        e('sensor.outside', '21.5', unit_of_measurement='°C', device_class='temperature', friendly_name='Outside'),
    )}


class FakeHA:
    states, calls, ignore_calls, redirect, ignore_fields, delays = {}, [], False, False, (), {}
    calendars, get_count = {}, 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body=None, headers=()):
            raw = json.dumps(body).encode() if body is not None else b''
            self.send_response(code)
            for k, v in headers:
                self.send_header(k, v)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _auth(self):
            if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
                self._send(401, {'message': 'unauthorized'})
                return False
            return True

        def do_GET(self):
            if FakeHA.redirect:
                return self._send(302, {}, (('Location', 'http://example.com/'),))
            if not self._auth():
                return
            FakeHA.get_count += 1
            parsed = urlsplit(self.path)
            if parsed.path == '/api/':
                return self._send(200, {'message': 'API running.'})
            if parsed.path == '/api/states':
                return self._send(200, list(FakeHA.states.values()))
            if parsed.path.startswith('/api/states/'):
                s = FakeHA.states.get(parsed.path[len('/api/states/'):])
                return self._send(200, s) if s else self._send(404, {'message': 'Entity not found.'})
            if parsed.path.startswith('/api/calendars/'):
                eid = parsed.path[len('/api/calendars/'):]
                evs = FakeHA.calendars.get(eid)
                return self._send(200, evs) if evs is not None else self._send(404, {'message': 'Calendar not found.'})
            self._send(404, {'message': 'not found'})

        def do_POST(self):
            if not self._auth():
                return
            raw = self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}'
            try:
                body = json.loads(raw)
            except ValueError:
                return self._send(400, {'message': 'bad JSON'})
            if not isinstance(body, dict):
                return self._send(400, {'message': 'JSON object expected'})
            _, _, _, domain, service = self.path.split('/')
            FakeHA.calls.append((domain, service, body))
            if domain == 'notify':
                return self._send(200, [])
            s = FakeHA.states.get(body.get('entity_id'))
            if s is None:
                return self._send(400, {'message': 'bad entity'})
            if (domain, service) in FakeHA.delays:      # a slow device: the state changes later
                apply = lambda: FakeHA.apply(s, domain, service, body)
                threading.Timer(FakeHA.delays[(domain, service)], apply).start()
            elif not FakeHA.ignore_calls:
                FakeHA.apply(s, domain, service, body)
            self._send(200, [s])

    @staticmethod
    def apply(s, domain, service, body):
            if True:
                a = s['attributes']
                if service == 'turn_on':
                    s['state'] = 'on'
                    if 'brightness_pct' in body and 'brightness' not in FakeHA.ignore_fields:
                        a['brightness'] = round(body['brightness_pct'] * 255 / 100)
                    elif domain == 'light' and not a.get('brightness'):
                        a['brightness'] = 255                       # back on at full brightness, as many bulbs do
                    if 'color_temp_kelvin' in body and 'color' not in FakeHA.ignore_fields:
                        a['color_mode'], a['color_temp_kelvin'] = 'color_temp', body['color_temp_kelvin']
                    if 'hs_color' in body and 'color' not in FakeHA.ignore_fields:
                        a['color_mode'], a['hs_color'] = 'hs', list(body['hs_color'])
                elif service == 'turn_off':
                    s['state'] = 'off'
                    if domain == 'light':                           # like Home Assistant: no brightness while off
                        a['brightness'] = None
                elif service == 'set_temperature':
                    a['temperature'] = body['temperature']
                elif service == 'volume_set':
                    a['volume_level'] = body['volume_level']
                elif service == 'volume_mute':
                    a['is_volume_muted'] = body['is_volume_muted']
                elif service == 'set_percentage':
                    a['percentage'] = body['percentage']
                elif service == 'set_hvac_mode':
                    s['state'] = body['hvac_mode']
                elif service in ('media_next_track', 'media_previous_track'):
                    pass                                  # track advanced; state stays playing/paused
                else:
                    s['state'] = {'media_play': 'playing', 'media_pause': 'paused', 'open_cover': 'open', 'close_cover': 'closed',
                                  'lock': 'locked', 'start': 'cleaning', 'return_to_base': 'returning'}.get(service, s['state'])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), FakeHA.Handler)
        threading.Thread(target=cls.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        FakeHA.states, FakeHA.calls, FakeHA.ignore_calls, FakeHA.redirect = initial_states(), [], False, False
        FakeHA.ignore_fields, FakeHA.delays, FakeHA.calendars, FakeHA.get_count = (), {}, {}, 0
        HA._sleep = lambda s: None

    def tearDown(self):
        import time
        HA._sleep = time.sleep

    def ha(self, token=TOKEN, **kw):
        kw.setdefault('windows', {})
        return HA.HomeAssistant(self.url, token, poll_s=0.01, verify_s=0.2, **kw)


class Configuration(Base):
    def test_url_rules(self):
        self.assertEqual(HA.validate_url('http://homeassistant.local:8123/'), 'http://homeassistant.local:8123')
        self.assertEqual(HA.validate_url('http://192.168.1.10:8123'), 'http://192.168.1.10:8123')
        self.assertEqual(HA.validate_url('https://ha.example.com'), 'https://ha.example.com')
        self.assertEqual(HA.validate_url('http://100.101.102.103:8123'), 'http://100.101.102.103:8123')   # Tailscale
        self.assertEqual(HA.validate_url('http://homeassistant.tail1234.ts.net:8123'), 'http://homeassistant.tail1234.ts.net:8123')
        for bad in ('http://ha.example.com', 'http://100.128.0.1:8123', 'ftp://192.168.1.10', 'http://user:pw@192.168.1.10', 'http://192.168.1.10/?x=1', ''):
            with self.subTest(bad=bad), self.assertRaises(HA.HABlocked):
                HA.validate_url(bad)

    def test_config_file_and_token_sources(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'home_assistant.json'
            self.assertIsNone(HA.load_config(p))
            HA.save_config('http://192.168.1.10:8123', 'MY_HA_TOKEN', path=p)
            cfg = HA.load_config(p)
            self.assertEqual(cfg, {'url': 'http://192.168.1.10:8123', 'token_env': 'MY_HA_TOKEN'})
            self.assertNotIn('token', p.read_text(encoding='utf-8').replace('token_env', ''))
        vault = SimpleNamespace(get=lambda name: 'from-vault' if name == HA.SECRET_NAME else None)
        self.assertEqual(HA.resolve_token(cfg, vault), 'from-vault')
        import os
        empty = SimpleNamespace(get=lambda name: None)
        os.environ['MY_HA_TOKEN'] = 'from-env'
        try:
            self.assertEqual(HA.resolve_token(cfg, empty), 'from-env')
        finally:
            del os.environ['MY_HA_TOKEN']
        with self.assertRaises(HA.HABlocked):
            HA.HomeAssistant('http://192.168.1.10:8123', None)

    def test_garbage_post_body_is_400_not_a_handler_crash(self):
        import http.client
        conn = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=2)
        try:
            conn.request('POST', '/api/services/switch/turn_on', body=b'{bad json',
                         headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 400)
        finally:
            conn.close()
        self.assertEqual(FakeHA.calls, [])          # nothing was applied from a garbage body

    def test_bad_token_and_redirect_refused(self):
        with self.assertRaises(HA.HABlocked):
            self.ha('wrong').ping()
        self.assertEqual(self.ha().ping()['ok'], True)
        FakeHA.redirect = True
        with self.assertRaises(HA.HAError):
            self.ha().ping()


class Bridge(Base):
    def test_listing_excludes_private_domains(self):
        ids = {s['entity_id'] for s in self.ha().states()}
        self.assertIn('light.living_room', ids)
        self.assertNotIn('camera.door', ids)
        self.assertNotIn('person.owner', ids)

    def test_brightness_with_readback_and_exact_undo(self):
        ha = self.ha()
        r = ha.act('light.living_room', 'set_brightness', 80)
        self.assertTrue(r['verified'])
        self.assertEqual(FakeHA.states['light.living_room']['attributes']['brightness'], 204)
        with self.assertRaises(HA.HABlocked):
            ha.act('light.living_room', 'set_brightness', 30)          # one pending Undo per device
        u = ha.undo('light.living_room')
        self.assertTrue(u['exact'])
        self.assertEqual(round(FakeHA.states['light.living_room']['attributes']['brightness'] * 100 / 255), 50)
        with self.assertRaises(HA.HABlocked):
            ha.undo('light.living_room')

    def test_on_off_temperature_and_volume(self):
        ha = self.ha()
        self.assertTrue(ha.act('switch.coffee', 'turn_on')['verified'])
        self.assertTrue(ha.undo('switch.coffee')['exact'])
        self.assertEqual(FakeHA.states['switch.coffee']['state'], 'off')
        self.assertTrue(ha.act('climate.hall', 'set_temperature', 21)['verified'])
        self.assertTrue(ha.undo('climate.hall')['exact'])
        self.assertEqual(FakeHA.states['climate.hall']['attributes']['temperature'], 19.0)
        self.assertTrue(ha.act('media_player.tv', 'set_volume', 35)['verified'])
        self.assertTrue(ha.act('media_player.tv', 'pause')['verified'])

    def test_policy_refusals_happen_before_anything_is_sent(self):
        ha = self.ha()
        for eid, action, value in (('lock.front_door', 'unlock', None), ('cover.garage', 'open', None),
                                   ('alarm_control_panel.home', 'disarm', None), ('light.living_room', 'explode', None),
                                   ('climate.hall', 'set_temperature', 45), ('light.living_room', 'set_brightness', 0),
                                   ('sensor.outside', 'turn_on', None), ('switch.coffee', 'turn_on', 5)):
            with self.subTest(eid=eid, action=action), self.assertRaises(HA.HABlocked):
                ha.act(eid, action, value)
        self.assertEqual(FakeHA.calls, [])
        self.assertIn('never unlocks', HA.policy_refusal('lock', 'unlock'))

    def test_allowed_physical_commands(self):
        ha = self.ha()
        self.assertTrue(ha.act('lock.front_door', 'lock')['verified'])
        self.assertTrue(ha.act('cover.blinds', 'open')['verified'])
        self.assertTrue(ha.act('vacuum.robot', 'return_to_base')['verified'])
        self.assertFalse(ha.act('vacuum.robot', 'start')['reversible'])

    def test_device_that_does_not_react_is_never_reported_done(self):
        FakeHA.ignore_calls = True
        r = self.ha().act('switch.coffee', 'turn_on')
        self.assertIs(r['verified'], False)
        self.assertEqual(r['after'], 'off')


class NewActions(Base):
    def test_color_temp_roundtrip_and_undo(self):
        ha = self.ha()
        r = ha.act('light.desk', 'set_color_temp', 3000)
        self.assertTrue(r['verified'])
        self.assertEqual(FakeHA.states['light.desk']['attributes']['color_temp_kelvin'], 3000)
        self.assertTrue(ha.undo('light.desk')['exact'])
        self.assertEqual(FakeHA.states['light.desk']['attributes']['color_temp_kelvin'], 2700)

    def test_color_temp_gating_and_range(self):
        ha = self.ha()
        self.assertNotIn('set_color_temp', HA.actions_for(FakeHA.states['light.living_room']))
        self.assertNotIn('set_color_temp', HA.actions_for(FakeHA.states['light.strip']))
        self.assertIn('set_color_temp', HA.actions_for(FakeHA.states['light.desk']))
        for bad in (1000, 7000, 'warm'):
            with self.subTest(bad=bad), self.assertRaises(HA.HABlocked):
                ha.act('light.desk', 'set_color_temp', bad)

    def test_color_roundtrip_and_undo(self):
        ha = self.ha()
        r = ha.act('light.strip', 'set_color', 120)
        self.assertTrue(r['verified'])
        self.assertEqual(FakeHA.states['light.strip']['attributes']['hs_color'], [120, 100])
        self.assertTrue(ha.undo('light.strip')['exact'])
        self.assertEqual(FakeHA.states['light.strip']['attributes']['hs_color'], [240.0, 80.0])
        self.assertNotIn('set_color', HA.actions_for(FakeHA.states['light.living_room']))
        with self.assertRaises(HA.HABlocked):
            ha.act('light.strip', 'set_color', 400)

    def test_fan_speed_and_undo(self):
        ha = self.ha()
        r = ha.act('fan.living_room', 'set_speed', 80)
        self.assertTrue(r['verified'])
        self.assertEqual(FakeHA.states['fan.living_room']['attributes']['percentage'], 80)
        self.assertTrue(ha.undo('fan.living_room')['exact'])

    def test_media_next_previous_mute(self):
        ha = self.ha()
        self.assertTrue(ha.act('media_player.tv', 'next')['verified'])
        self.assertTrue(ha.act('media_player.tv', 'previous')['verified'])
        r = ha.act('media_player.tv', 'set_mute', 1)
        self.assertTrue(r['verified'])
        self.assertTrue(FakeHA.states['media_player.tv']['attributes']['is_volume_muted'])
        self.assertTrue(ha.undo('media_player.tv')['exact'])
        self.assertFalse(FakeHA.states['media_player.tv']['attributes']['is_volume_muted'])

    def test_mode_and_undo(self):
        ha = self.ha()
        r = ha.act('climate.hall', 'set_mode', 'cool')
        self.assertTrue(r['verified'])
        self.assertEqual(FakeHA.states['climate.hall']['state'], 'cool')
        self.assertTrue(ha.undo('climate.hall')['exact'])
        self.assertEqual(FakeHA.states['climate.hall']['state'], 'heat')
        with self.assertRaises(HA.HABlocked):
            ha.act('climate.hall', 'set_mode', 'eco')


class ExactUndoAndSlowDevices(Base):
    def test_light_undo_restores_brightness_and_colour_temperature(self):
        ha = self.ha()
        self.assertTrue(ha.act('light.desk', 'turn_off')['verified'])
        u = ha.undo('light.desk')
        self.assertTrue(u['exact'])
        a = FakeHA.states['light.desk']['attributes']
        self.assertEqual((FakeHA.states['light.desk']['state'], round(a['brightness'] * 100 / 255), a['color_temp_kelvin']),
                         ('on', 40, 2700))
        self.assertEqual(FakeHA.calls[-1][2], {'entity_id': 'light.desk', 'brightness_pct': 40, 'color_temp_kelvin': 2700})

    def test_light_undo_restores_hue_and_saturation(self):
        ha = self.ha()
        self.assertTrue(ha.act('light.strip', 'set_brightness', 30)['verified'])
        self.assertTrue(ha.undo('light.strip')['exact'])
        self.assertEqual(FakeHA.states['light.strip']['attributes']['hs_color'], [240.0, 80.0])

    def test_undo_that_loses_the_colour_is_not_called_exact(self):
        ha = self.ha()
        self.assertTrue(ha.act('light.desk', 'turn_off')['verified'])
        FakeHA.ignore_fields = ('brightness',)              # the bulb comes back on, but at 100 %
        self.assertFalse(ha.undo('light.desk')['exact'])

    def test_media_player_undo_resumes_playback(self):
        ha = self.ha()
        self.assertTrue(ha.act('media_player.tv', 'turn_off')['verified'])
        u = ha.undo('media_player.tv')
        self.assertTrue(u['exact'])
        self.assertEqual(FakeHA.states['media_player.tv']['state'], 'playing')
        self.assertEqual([c[1] for c in FakeHA.calls[-2:]], ['turn_on', 'media_play'])

    def test_read_back_windows(self):
        ha = HA.HomeAssistant(self.url, TOKEN)
        self.assertEqual(ha.window('switch.coffee', 'turn_on'), 6.0)
        self.assertEqual(ha.window('vacuum.robot', 'start'), 20.0)
        self.assertEqual(ha.window('cover.blinds', 'open'), 60.0)
        slow = HA.HomeAssistant(self.url, TOKEN, latency_hint=lambda eid, act: 14.0 if eid == 'switch.coffee' else None)
        self.assertEqual(slow.window('switch.coffee', 'turn_on'), 29.0)      # 2 x learned p95 + 1
        huge = HA.HomeAssistant(self.url, TOKEN, latency_hint=lambda eid, act: 500)
        self.assertEqual(huge.window('switch.coffee', 'turn_on'), HA.MAX_VERIFY_S)
        broken = HA.HomeAssistant(self.url, TOKEN, latency_hint=lambda eid, act: 1 / 0)
        self.assertEqual(broken.window('switch.coffee', 'turn_on'), 6.0)

    def test_slow_device_is_verified_inside_its_window(self):
        FakeHA.delays = {('vacuum', 'start'): 0.5}                      # reacts half a second after the call
        r = self.ha(windows={('vacuum', 'start'): 5.0}).act('vacuum.robot', 'start')
        self.assertTrue(r['verified'])
        self.assertEqual(r['window_s'], 5.0)

    def test_confirm_reads_again_later(self):
        FakeHA.ignore_calls = True                                      # no reaction inside the window
        ha = self.ha()
        self.assertIs(ha.act('switch.coffee', 'turn_on')['verified'], False)
        self.assertFalse(ha.confirm('switch.coffee', 'turn_on')['verified'])
        FakeHA.states['switch.coffee']['state'] = 'on'                  # the device catches up later
        self.assertTrue(ha.confirm('switch.coffee', 'turn_on')['verified'])


class Fabric(Base):
    def setUp(self):
        super().setUp()
        self.reg, self.bridge = Registry(), self.ha()
        self.assertEqual(ingest_home_assistant(self.reg, self.bridge, b'salt')['status'], 'OK')
        self.keys = {d['ha_entity']: k for k, d in self.reg.devices.items() if d.get('ha_entity')}
        ctx = SimpleNamespace(fabric_registry=self.reg, fabric_snapshot=self.reg.snapshot(),
                              fabric_adapters=lambda p=None: {'home_assistant': self.bridge})
        self.ex = Executor(ctx)

    def test_graph_is_pseudonymized_and_categorized(self):
        snap = self.reg.snapshot()
        self.assertNotIn('light.living_room', json.dumps(snap))
        cats = {self.reg.devices[k]['category'] for k in self.keys.values()}
        self.assertTrue({'light', 'plug', 'thermostat', 'media_player', 'cover', 'lock', 'robot', 'sensor', 'alarm'} <= cats)
        garage = self.reg.devices[self.keys['cover.garage']]
        self.assertEqual([c.status for (n, _), c in garage['capabilities'].items() if n == 'ha_control'], ['BLOCKED'])

    def test_primitives_go_through_consent_readback_and_undo(self):
        key = self.keys['light.living_room']
        self.assertEqual(self.ex.execute('ha_set', key, {'action': 'turn_off'})['state'], 'BLOCKED')     # no consent
        self.assertEqual(FakeHA.calls, [])
        r = self.ex.execute('ha_set', key, {'action': 'turn_off'}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after'], r['verified']), ('VERIFIED', 'on', 'off', True))
        r = self.ex.execute('ha_undo', key, {}, consent=True)
        self.assertEqual((r['state'], r['after']), ('REVERTED', 'on'))
        self.assertEqual(self.ex.execute('read_facts', key, {})['state'], 'VERIFIED')
        r = self.ex.execute('ha_command', self.keys['cover.garage'], {'action': 'open'}, consent=True)
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('Garage', r['errors'][0])
        self.assertEqual(self.ex.execute('ha_command', self.keys['lock.front_door'], {'action': 'lock'}, consent=True)['state'], 'VERIFIED')
        self.assertEqual(self.ex.execute('ha_set', key, {'action': 'unlock'}, consent=True)['state'], 'BLOCKED')   # not in schema


class _FakeWSConn:
    """Deterministic in-memory Home Assistant /api/websocket transport for unit tests."""
    def __init__(self, expected_token=TOKEN):
        self.expected_token = expected_token
        self.sent = []
        self._in = queue.Queue()
        self._in.put(json.dumps({'type': 'auth_required', 'ha_version': '2026.1.0'}))

    def send(self, raw):
        msg = json.loads(raw)
        self.sent.append(msg)
        if msg.get('type') == 'auth':
            if msg.get('access_token') == self.expected_token:
                self._in.put(json.dumps({'type': 'auth_ok', 'ha_version': '2026.1.0'}))
            else:
                self._in.put(json.dumps({'type': 'auth_invalid', 'message': 'Invalid access token'}))
        elif msg.get('type') == 'subscribe_events':
            self._in.put(json.dumps({'id': msg.get('id'), 'type': 'result', 'success': True, 'result': None}))

    def recv(self, timeout=1.0):
        try:
            item = self._in.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError('ws recv timeout')
        if item is None:
            raise EOFError('ws closed')
        return item

    def push_state_changed(self, entity_id, old_state, new_state):
        self._in.put(json.dumps({
            'id': 1,
            'type': 'event',
            'event': {
                'event_type': 'state_changed',
                'data': {'entity_id': entity_id, 'old_state': old_state, 'new_state': new_state},
            },
        }))

    def close(self):
        self._in.put(None)


class PersistentUndo(Base):
    def test_undo_survives_restart_via_disk_store(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d) / 'ha_undo.json'
            ha1 = self.ha(undo_store_path=store)
            self.assertTrue(ha1.act('light.desk', 'turn_off')['verified'])
            self.assertTrue(store.exists())
            self.assertIn('light.desk', ha1._before)

            ha2 = self.ha(undo_store_path=store)
            self.assertIn('light.desk', ha2._before)
            u = ha2.undo('light.desk')
            self.assertTrue(u['exact'])
            self.assertEqual(FakeHA.states['light.desk']['state'], 'on')
            self.assertEqual(FakeHA.states['light.desk']['attributes']['color_temp_kelvin'], 2700)
            self.assertEqual(ha2.undo_history(), [])

    def test_openbridge_data_dir_env_persists_undo(self):
        with tempfile.TemporaryDirectory() as d:
            prev = os.environ.get('OPENBRIDGE_DATA_DIR')
            os.environ['OPENBRIDGE_DATA_DIR'] = d
            try:
                ha1 = self.ha()
                self.assertTrue(ha1.act('switch.coffee', 'turn_on')['verified'])
                self.assertTrue((Path(d) / 'ha_undo.json').exists())
                ha2 = self.ha()
                self.assertTrue(ha2.undo()['exact'])
                self.assertEqual(FakeHA.states['switch.coffee']['state'], 'off')
            finally:
                if prev is None:
                    os.environ.pop('OPENBRIDGE_DATA_DIR', None)
                else:
                    os.environ['OPENBRIDGE_DATA_DIR'] = prev

    def test_lifo_stack_per_entity_and_cross_entity(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d) / 'ha_undo.json'
            ha = self.ha(undo_store_path=store, undo_depth=3)
            self.assertTrue(ha.act('light.living_room', 'set_brightness', 80)['verified'])
            self.assertTrue(ha.act('switch.coffee', 'turn_on')['verified'])
            self.assertTrue(ha.act('light.living_room', 'set_brightness', 20)['verified'])

            # New instance reloads full LIFO stack from disk
            ha2 = self.ha(undo_store_path=store, undo_depth=3)
            self.assertEqual([e['entity_id'] for e in ha2.undo_history()],
                             ['light.living_room', 'switch.coffee', 'light.living_room'])
            # First LIFO pop: light.living_room 20% -> 80%
            u1 = ha2.undo()
            self.assertEqual(u1['entity'], 'light.living_room')
            self.assertTrue(u1['exact'])
            self.assertEqual(round(FakeHA.states['light.living_room']['attributes']['brightness'] * 100 / 255), 80)
            # Second LIFO pop: switch.coffee on -> off
            u2 = ha2.undo()
            self.assertEqual(u2['entity'], 'switch.coffee')
            self.assertTrue(u2['exact'])
            self.assertEqual(FakeHA.states['switch.coffee']['state'], 'off')
            # Third LIFO pop: light.living_room 80% -> original 50%
            u3 = ha2.undo('light.living_room')
            self.assertTrue(u3['exact'])
            self.assertEqual(round(FakeHA.states['light.living_room']['attributes']['brightness'] * 100 / 255), 50)
            with self.assertRaises(HA.HABlocked):
                ha2.undo()


class WebSocketRealtime(Base):
    def test_ws_state_changed_updates_cache_and_falls_back_on_disconnect(self):
        conn = _FakeWSConn()
        ha = self.ha(ws_factory=lambda url, timeout: conn, ws_reconnect=False)
        self.addCleanup(ha.stop_ws)
        changed = threading.Event()
        seen = []
        ha.subscribe_state_changes(lambda eid, old, new: (seen.append((eid, new['state'] if new else None)), changed.set()))

        self.assertTrue(ha.start_ws(timeout=2.0))
        self.assertTrue(ha.ws_connected)
        self.assertEqual([m['type'] for m in conn.sent[:2]], ['auth', 'subscribe_events'])

        before_gets = FakeHA.get_count
        conn.push_state_changed(
            'light.living_room',
            FakeHA.states['light.living_room'],
            {'entity_id': 'light.living_room', 'state': 'off', 'attributes': {'brightness': None, 'friendly_name': 'Living room'}},
        )
        self.assertTrue(changed.wait(2.0))
        self.assertEqual(seen[-1], ('light.living_room', 'off'))
        # Served from live WS cache without any REST GET
        self.assertEqual(ha.state('light.living_room')['state'], 'off')
        self.assertEqual(FakeHA.get_count, before_gets)

        # Disconnect WS -> transparent REST fallback returns FakeHA's REST state ('on')
        conn.close()
        deadline = time.monotonic() + 2.0
        while ha.ws_connected and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(ha.ws_connected)
        self.assertEqual(ha.state('light.living_room')['state'], 'on')
        self.assertGreater(FakeHA.get_count, before_gets)

    def test_ws_failure_and_auth_invalid_fallback_to_rest(self):
        def broken(url, timeout):
            raise ConnectionRefusedError('ws down')

        ha = self.ha(ws_factory=broken, ws_reconnect=False)
        self.addCleanup(ha.stop_ws)
        self.assertFalse(ha.start_ws(timeout=1.0))
        self.assertFalse(ha.ws_connected)
        self.assertEqual(ha.state('light.living_room')['state'], 'on')

        bad_auth_conn = _FakeWSConn(expected_token='different-token')
        ha2 = self.ha(ws_factory=lambda url, timeout: bad_auth_conn, ws_reconnect=True)
        self.addCleanup(ha2.stop_ws)
        self.assertFalse(ha2.start_ws(timeout=1.0))
        self.assertTrue(ha2._ws.auth_failed)
        self.assertEqual(ha2.state('switch.coffee')['state'], 'off')


class CapacityAndExtendedDomains(Base):
    def setUp(self):
        super().setUp()
        FakeHA.states['camera.door']['attributes']['entity_picture'] = '/api/camera_proxy/camera.door?token=abc'
        FakeHA.states['camera.door']['attributes']['motion_detection'] = True
        FakeHA.states['person.owner']['attributes'].update({'source': 'device_tracker.phone', 'latitude': 48.85, 'longitude': 2.35})
        FakeHA.states['device_tracker.phone'] = {
            'entity_id': 'device_tracker.phone', 'state': 'home',
            'attributes': {'friendly_name': 'Phone', 'source_type': 'gps', 'battery_level': 84},
        }
        FakeHA.states['zone.home'] = {
            'entity_id': 'zone.home', 'state': '1',
            'attributes': {'friendly_name': 'Home', 'latitude': 48.85, 'longitude': 2.35, 'radius': 100, 'passive': False},
        }
        FakeHA.states['calendar.family'] = {
            'entity_id': 'calendar.family', 'state': 'on',
            'attributes': {'friendly_name': 'Family', 'message': 'Dinner', 'start_time': '2026-12-13 19:00:00'},
        }
        FakeHA.calendars['calendar.family'] = [
            {'summary': 'Dinner', 'start': {'dateTime': '2026-12-13T19:00:00Z'}, 'end': {'dateTime': '2026-12-13T20:30:00Z'},
             'location': 'Home', 'description': 'Family meal'},
        ]

    def test_max_entities_default_param_env_and_unlimited(self):
        self.assertEqual(HA.MAX_ENTITIES, 2000)
        for i in range(15):
            FakeHA.states['sensor.extra_%d' % i] = {'entity_id': 'sensor.extra_%d' % i, 'state': str(i), 'attributes': {}}
        self.assertEqual(len(self.ha(max_entities=5).states()), 5)
        self.assertGreater(len(self.ha(max_entities=0).states()), 15)
        prev = os.environ.get('OB_HA_MAX_ENTITIES')
        os.environ['OB_HA_MAX_ENTITIES'] = '4'
        try:
            self.assertEqual(len(self.ha().states()), 4)
        finally:
            if prev is None:
                os.environ.pop('OB_HA_MAX_ENTITIES', None)
            else:
                os.environ['OB_HA_MAX_ENTITIES'] = prev
        with self.assertRaises(HA.HABlocked):
            self.ha(max_entities=-1)

    def test_safe_observation_calendar_and_notify(self):
        ha = self.ha()
        # Default states() still excludes private/extended domains
        default_ids = {s['entity_id'] for s in ha.states()}
        for eid in ('camera.door', 'person.owner', 'device_tracker.phone', 'zone.home', 'calendar.family'):
            self.assertNotIn(eid, default_ids)
        ext_ids = {s['entity_id'] for s in ha.states(include_extended=True)}
        for eid in ('camera.door', 'person.owner', 'device_tracker.phone', 'zone.home', 'calendar.family'):
            self.assertIn(eid, ext_ids)

        cam = ha.camera_info('camera.door')
        self.assertEqual(cam['entity_picture'], '/api/camera_proxy/camera.door?token=abc')
        self.assertTrue(cam['attributes']['motion_detection'])
        self.assertEqual(ha.observe('person.owner')['state'], 'home')
        self.assertEqual(ha.observe('device_tracker.phone')['attributes']['battery_level'], 84)
        self.assertEqual(ha.observe('zone.home')['attributes']['radius'], 100)
        self.assertEqual(len(ha.observe_domain('zone')), 1)

        events = ha.calendar_events('calendar.family', '2026-12-13T00:00:00Z', '2026-12-14T00:00:00Z')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['summary'], 'Dinner')

        sent = ha.notify('notify.mobile_app_phone', 'Front door locked', title='OpenBridge')
        self.assertEqual(sent['service'], 'notify.mobile_app_phone')
        self.assertTrue(sent['sent'])
        self.assertEqual(FakeHA.calls[-1], ('notify', 'mobile_app_phone', {'message': 'Front door locked', 'title': 'OpenBridge'}))

    def test_fail_closed_security_preserved_on_extended_and_restricted_domains(self):
        ha = self.ha()
        for eid, action in (
            ('lock.front_door', 'unlock'),
            ('cover.garage', 'open'),
            ('alarm_control_panel.home', 'disarm'),
            ('camera.door', 'turn_off'),
            ('person.owner', 'turn_on'),
            ('device_tracker.phone', 'turn_off'),
            ('zone.home', 'turn_off'),
            ('calendar.family', 'turn_off'),
        ):
            with self.subTest(eid=eid, action=action), self.assertRaises(HA.HABlocked):
                ha.act(eid, action)
        with self.assertRaises(HA.HABlocked):
            ha.observe('lock.front_door')
        with self.assertRaises(HA.HABlocked):
            ha.camera_info('light.living_room')
        with self.assertRaises(HA.HABlocked):
            ha.calendar_events('calendar.family', 'bad-date', '2026-12-14T00:00:00Z')
        with self.assertRaises(HA.HABlocked):
            ha.notify('../evil', 'hello')
        with self.assertRaises(HA.HABlocked):
            ha.notify('mobile_app_phone', '   ')
        self.assertEqual(FakeHA.calls, [])


if __name__ == '__main__':
    unittest.main()
