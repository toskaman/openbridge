"""PanelDriver: pushes fabric devices as tiles to a connected CrowPanel and
executes allowlisted tap actions. Fake bridge/server (SIMULATED)."""
import threading
import time
import unittest
from types import SimpleNamespace

from src.adapters.windows_bridge import BridgeUnavailable
from src.runtime.panel_driver import PanelDriver


def _wait_until(pred, timeout=4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return pred()


LIGHT = {'key': 'dev-light1', 'name': 'Lampe salon', 'category': 'light',
         'status': 'on', 'capabilities': []}
TV = {'key': 'dev-tv1', 'name': 'TV salon', 'category': 'tv',
      'status': 'off', 'capabilities': []}


class FakeBridge:
    def __init__(self):
        self.hello = None
        self.calls = []
        self.poll_events = []
        self.fail_first_tiles = False
        self._tiles_failed = False
        self._lock = threading.Lock()

    def connected(self):
        return self.hello is not None

    def _send(self, method, params=None, timeout=10.0, expected_conn=None):
        params = params or {}
        with self._lock:
            self.calls.append((method, params))
            if method == 'panel.set_tiles' and self.fail_first_tiles and not self._tiles_failed:
                self._tiles_failed = True
                raise BridgeUnavailable('panel.set_tiles: no answer (simulated first-pailure)')
            if method == 'panel.poll':
                events, self.poll_events = self.poll_events, []
                return {'events': events}
        return {'ok': True}

    def sent(self, method):
        with self._lock:
            return [p for m, p in self.calls if m == method]


class FakeTapExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, primitive_id, device_key, params, consent=False):
        self.calls.append((primitive_id, device_key, dict(params or {}), consent))
        return {'state': 'EXECUTED', 'after': 'off'}


def _server(devices):
    return SimpleNamespace(fabric_snapshot={'devices': list(devices)},
                           fabric_registry=None, runtime_executor=None)


class TestPanelDriver(unittest.TestCase):
    def _start(self, bridge, server, tap=None):
        driver = PanelDriver(server, bridge, tick_s=0.05, tap_executor=tap)
        driver.start()
        self.addCleanup(driver.stop)
        return driver

    def test_no_panel_no_tiles(self):
        bridge = FakeBridge()
        self._start(bridge, _server([LIGHT]))
        time.sleep(0.4)
        self.assertEqual(bridge.sent('panel.set_tiles'), [])

    def test_panel_pushes_tiles_and_tap_toggles_off(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        tap = FakeTapExecutor()
        driver = self._start(bridge, _server([LIGHT, TV]), tap=tap)
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        by_id = {t['id']: t for t in tiles}
        self.assertIn('dev-light1', by_id)
        self.assertEqual(by_id['dev-light1']['label'], 'Lampe salon')
        self.assertEqual(by_id['dev-light1']['state'], 'ALLUMÉ')
        self.assertIn('dev-tv1', by_id)
        dev_rows = bridge.sent('panel.set_devices')[-1].get('devices') or []
        rows_by_id = {d['id']: d for d in dev_rows}
        self.assertEqual(rows_by_id['dev-light1']['state'], 'on')
        self.assertIn('Lumière', rows_by_id['dev-light1']['kind'])
        self.assertEqual(rows_by_id['dev-tv1']['state'], 'off')
        # Tap on the lit lamp: current state 'on' -> choose the OFF action.
        bridge.poll_events = [{'id': 'dev-light1'}]
        self.assertTrue(_wait_until(lambda: len(tap.calls) == 1, 4.0))
        primitive, key, params, consent = tap.calls[0]
        self.assertEqual((primitive, key, consent), ('esphome_light_setting', 'dev-light1', True))
        self.assertEqual(params.get('value'), 'off')
        loop_thread = driver._loop_thread
        driver.stop()
        self.assertIsNotNone(loop_thread)
        loop_thread.join(timeout=3.0)
        self.assertFalse(loop_thread.is_alive())

    def test_device_set_change_rebuilds_tiles(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        server = _server([LIGHT])
        self._start(bridge, server, tap=FakeTapExecutor())
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) == 1, 4.0))
        server.fabric_snapshot = {'devices': [LIGHT, TV]}
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) >= 2, 6.0))
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        self.assertEqual({t['id'] for t in tiles}, {'dev-light1', 'dev-tv1'})

    def test_loop_death_backoff_restarts(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        bridge.fail_first_tiles = True
        self._start(bridge, _server([LIGHT]), tap=FakeTapExecutor())
        # First push fails inside PanelLoop.run (loop dies); supervisor backoff then restarts.
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) >= 2, 6.0))


def _tuya_switch(key, name, on):
    return {'key': key, 'name': name, 'category': 'switch', 'status': '',
            'adapter': 'tuya_local', 'profile': 'tuya-switch-v1', 'capabilities': [],
            'facts': {'switch_1': {'value': on, 'verified': True}}}


WEBOS_MEDIA = {'key': 'dev-webos-media', 'name': '[LG] webOS TV NANO816NA', 'category': 'media',
               'status': '', 'capabilities': [{'name': 'media_control', 'level': 'write'}],
               'possibly_same_as': ['dev-webos-tv', 'dev-webos-main']}
WEBOS_TV = {'key': 'dev-webos-tv', 'name': '[LG] webOS TV NANO816NA', 'category': 'tv',
            'status': '', 'capabilities': [],
            'possibly_same_as': ['dev-webos-media', 'dev-webos-main']}
WEBOS_MAIN = {'key': 'dev-webos-main', 'name': 'WEBOS', 'category': 'media',
              'status': '', 'capabilities': [], 'possibly_same_as': ['dev-webos-tv']}
BLE_A = {'key': 'dev-blea', 'name': 'BLE advertiser', 'category': 'ble', 'status': '', 'capabilities': []}
BLE_B = {'key': 'dev-bleb', 'name': 'BLE advertiser', 'category': 'ble', 'status': '', 'capabilities': []}
BLE_C = {'key': 'dev-blec', 'name': 'BLE advertiser', 'category': 'ble', 'status': '', 'capabilities': []}
SENSOR_X = {'key': 'dev-sensorx', 'name': 'Capteur X', 'category': 'sensor',
            'status': '', 'capabilities': []}


class TestPanelDriverV2(unittest.TestCase):
    def _start(self, bridge, server, tap=None):
        driver = PanelDriver(server, bridge, tick_s=0.05, tap_executor=tap)
        driver.start()
        self.addCleanup(driver.stop)
        return driver

    def _panel(self, bridge):
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        return bridge

    def test_dedupe_webos_and_ble_noise(self):
        bridge = self._panel(FakeBridge())
        devices = [WEBOS_MEDIA, WEBOS_TV, WEBOS_MAIN, BLE_A, BLE_B, BLE_C,
                   _tuya_switch('dev-couloir', 'Lumière Couloir', False),
                   _tuya_switch('dev-salon', 'Lumière Salon', True)]
        self._start(bridge, _server(devices), tap=FakeTapExecutor())
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        ids = [t['id'] for t in tiles]
        self.assertEqual(ids.count('dev-webos-tv'), 1)
        self.assertNotIn('dev-webos-media', ids)
        self.assertNotIn('dev-blea', ids)
        self.assertIn('dev-couloir', ids)
        self.assertIn('dev-salon', ids)
        rows = bridge.sent('panel.set_devices')[-1].get('devices') or []
        row_ids = [r['id'] for r in rows]
        self.assertEqual(row_ids.count('dev-webos-tv'), 1)
        self.assertEqual(len([r for r in rows if 'BLE advertiser' in r['name']]), 1)
        self.assertIn('(×3)', [r['name'] for r in rows if 'BLE advertiser' in r['name']][0])

    def test_tuya_switch_real_states_and_tap(self):
        bridge = self._panel(FakeBridge())
        tap = FakeTapExecutor()
        devices = [_tuya_switch('dev-couloir', 'Lumière Couloir', False),
                   _tuya_switch('dev-salon', 'Lumière Salon', True)]
        self._start(bridge, _server(devices), tap=tap)
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        tiles = {t['id']: t for t in (bridge.sent('panel.set_tiles')[-1].get('tiles') or [])}
        self.assertEqual(tiles['dev-couloir']['state'], 'ÉTEINT')
        self.assertEqual(tiles['dev-salon']['state'], 'ALLUMÉ')
        self.assertEqual(tiles['dev-couloir'].get('state_class'), 'off')
        self.assertEqual(tiles['dev-salon'].get('state_class'), 'on')
        bridge.poll_events = [{'id': 'dev-couloir'}]
        self.assertTrue(_wait_until(lambda: len(tap.calls) == 1, 4.0))
        primitive, key, params, consent = tap.calls[0]
        self.assertEqual((primitive, key, consent), ('tuya_command', 'dev-couloir', True))
        self.assertEqual(params.get('command'), 'turn_on')

    def test_unknown_state_never_pret(self):
        bridge = self._panel(FakeBridge())
        self._start(bridge, _server([SENSOR_X]), tap=FakeTapExecutor())
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        self.assertEqual(tiles[0]['state'], 'INCONNU')
        rows = bridge.sent('panel.set_devices')[-1].get('devices') or []
        self.assertEqual(rows[0]['state'], 'unknown')

    def test_device_row_tap_executes_toggle(self):
        bridge = self._panel(FakeBridge())
        tap = FakeTapExecutor()
        self._start(bridge, _server([_tuya_switch('dev-salon', 'Lumière Salon', True)]), tap=tap)
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        bridge.poll_events = [{'id': 'dev-salon', 'device': True}]
        self.assertTrue(_wait_until(lambda: len(tap.calls) == 1, 4.0))
        primitive, key, params, consent = tap.calls[0]
        self.assertEqual((primitive, key), ('tuya_command', 'dev-salon'))
        self.assertEqual(params.get('command'), 'turn_off')

    def test_tap_rereads_live_registry_not_frozen_snapshot(self):
        from src.runtime.panel_driver import build_bindings
        live = _tuya_switch('dev-salon', 'Lumière Salon', True)
        frozen = _tuya_switch('dev-salon', 'Lumière Salon', True)

        class _Registry:
            def snapshot(self):
                return {'devices': [live]}

        class _FlipExecutor:
            def __init__(self):
                self.calls = []

            def execute(self, primitive_id, device_key, params, consent=False):
                self.calls.append((primitive_id, device_key, dict(params or {}), consent))
                cmd = (params or {}).get('command')
                live['facts']['switch_1'] = {'value': cmd == 'turn_on', 'verified': True,
                                              'sources': ['TUYA_LOCAL']}
                return {'state': 'VERIFIED',
                        'after': {'switch_1': {'value': cmd == 'turn_on'}}}

        server = SimpleNamespace(fabric_snapshot={'devices': [frozen]},
                                 fabric_registry=_Registry(), runtime_executor=None)
        ex = _FlipExecutor()
        bindings = build_bindings(server, [frozen], tap_executor=ex)
        b = next(x for x in bindings if x['id'] == 'dev-salon')
        self.assertEqual(b['get_state'](), 'ALLUMÉ')
        self.assertEqual(b['on_tap'](), 'ÉTEINT')
        self.assertEqual(ex.calls[-1][2].get('command'), 'turn_off')
        self.assertEqual(b['get_state'](), 'ÉTEINT')
        self.assertEqual(b['on_tap'](), 'ALLUMÉ')
        self.assertEqual(ex.calls[-1][2].get('command'), 'turn_on')
        self.assertEqual(b['get_state'](), 'ALLUMÉ')

    def test_validators_caps_v2(self):
        from src.adapters.crowpanel import (
            DEVICE_STATES, _validate_devices, _validate_label, _validate_state, _validate_tiles)
        self.assertEqual(_validate_label('x' * 36), 'x' * 36)
        self.assertEqual(_validate_state('x' * 20), 'x' * 20)
        tiles = _validate_tiles([{'id': 'dev-x1', 'label': 'x' * 36, 'state': 'y' * 20,
                                  'kind': 'Lumière', 'meta': 'Tuya', 'state_class': 'on',
                                  'controllable': True}])
        self.assertEqual(tiles[0]['state_class'], 'on')
        self.assertTrue(tiles[0]['controllable'])
        rows = _validate_devices([
            {'id': f'dev-{i:02d}', 'name': 'N', 'kind': 'Lumière · Tuya local',
             'state': 'info', 'detail': '21.5 °C', 'meta': 'Tuya', 'controllable': False}
            for i in range(24)])
        self.assertEqual(len(rows), 24)
        for s in ('on', 'off', 'info', 'unknown'):
            self.assertIn(s, DEVICE_STATES)


if __name__ == '__main__':
    unittest.main()
